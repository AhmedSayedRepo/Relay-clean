package com.relay.agent.presentation

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.relay.agent.RelayApplication
import com.relay.agent.domain.SyncOutcome
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/** One message for one tap; [id] makes the same text show again on the next tap. */
data class Notice(val text: String, val id: Long)

/** Where a tapped "Sync now" is: [DONE] shows its tick for a moment. */
enum class SyncRun { IDLE, RUNNING, DONE }

private const val DONE_SHOWN_MILLIS = 1800L

class AgentViewModel(application: Application) : AndroidViewModel(application) {
    private val app = application as RelayApplication
    val status = app.controller.status

    // Every button answers with a message. The status message alone was not
    // enough: a later refresh (returning from the folder picker, the end of a
    // sync) cleared it before it showed, and the same text twice showed once.
    private val notices = MutableStateFlow<Notice?>(null)
    val notice: StateFlow<Notice?> = notices.asStateFlow()
    private var count = 0L

    private val runs = MutableStateFlow(SyncRun.IDLE)
    val syncRun: StateFlow<SyncRun> = runs.asStateFlow()

    private fun tell(text: String?) {
        if (text != null) notices.value = Notice(text, ++count)
    }

    private fun latest(): String? = status.value.message

    fun enroll(challenge: String) {
        viewModelScope.launch {
            val outcome = app.controller.enroll(challenge)
            val enrolled = latest()
            if (outcome == SyncOutcome.SUCCESS) app.controller.sync()
            app.scheduler.schedule()
            tell(enrolled)
        }
    }

    fun sync() {
        if (runs.value == SyncRun.RUNNING) return
        runs.value = SyncRun.RUNNING
        viewModelScope.launch {
            var done = false
            try {
                val pulled = app.controller.sync()
                val synced = latest()
                val pushed = app.controller.upload()
                val uploaded = latest()
                app.imageCollector.collect()
                val images = app.imageUploader.upload()
                app.controller.refreshPrivacyState()
                app.scheduler.schedule()
                tell(uploaded ?: synced)
                // The tick only when everything went and nothing is left waiting.
                done = listOf(pulled, pushed, images).all { it == SyncOutcome.SUCCESS } &&
                    status.value.queuedEventCount == 0 && status.value.queuedImageCount == 0
            } finally {
                runs.value = if (done) SyncRun.DONE else SyncRun.IDLE
            }
            if (done) {
                delay(DONE_SHOWN_MILLIS)
                runs.compareAndSet(SyncRun.DONE, SyncRun.IDLE)
            }
        }
    }

    fun setSmsConsent(value: Boolean) {
        viewModelScope.launch {
            app.controller.setLocalSmsConsent(value)
            tell(latest())
        }
    }

    fun permissionChanged() {
        viewModelScope.launch { app.controller.refreshPrivacyState() }
    }

    fun setImageConsent(value: Boolean) {
        viewModelScope.launch {
            app.controller.setLocalImageConsent(value)
            tell(latest())
            app.scheduler.schedule()
        }
    }

    fun approveImageSource(treeUri: String) {
        viewModelScope.launch {
            val sourceId = app.store.read().configuration?.images?.sources?.firstOrNull()?.id
                ?: return@launch
            app.controller.approveImageSource(sourceId, treeUri)
            tell(latest())
            app.scheduler.schedule()
        }
    }

    fun addImageFolder(treeUri: String) {
        viewModelScope.launch {
            app.controller.addImageFolder(treeUri)
            tell(latest())
            app.uploadScheduler.enqueue()
        }
    }

    fun removeImageFolder(treeUri: String) {
        viewModelScope.launch {
            app.controller.removeImageFolder(treeUri)
            tell(latest())
        }
    }

    fun clearImageSource() {
        viewModelScope.launch {
            app.controller.clearImageSource()
            tell(latest())
        }
    }

    fun discardQueuedImages() {
        viewModelScope.launch {
            app.binaryOutbox.discardAll()
            app.controller.refreshPrivacyState()
            tell(IMAGES_DISCARDED)
        }
    }

    /** Catches up bank SMS from the inbox; [done] gets how many were queued. */
    fun catchUpSms(done: (Int) -> Unit) {
        viewModelScope.launch { done(app.catchUpSms()) }
    }

    fun discardQueuedEvents() {
        viewModelScope.launch {
            app.controller.discardQueuedEvents()
            tell(latest())
        }
    }

    companion object {
        const val IMAGES_DISCARDED = "Queued images discarded locally."
    }
}
