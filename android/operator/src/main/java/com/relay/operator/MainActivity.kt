package com.relay.operator

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.graphics.drawable.toDrawable
import androidx.core.graphics.toColorInt
import androidx.core.net.toUri
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.updatePadding
import androidx.fragment.app.FragmentActivity

/** The operator portal as an app: one WebView kept to the Relay server. */
class MainActivity : FragmentActivity() {
    private lateinit var web: WebView
    private lateinit var refresh: SideSwipeRefresh
    private lateinit var offline: View
    private lateinit var offlineTitle: TextView
    private lateinit var offlineBody: TextView
    private lateinit var offlineRetry: Button
    private lateinit var lock: AppLock
    private lateinit var root: FrameLayout
    private var lockScreen: LockScreen? = null
    private var promptDue = false
    private val portal: Uri = (BuildConfig.RELAY_BASE_URL + "operator/").toUri()

    // A page's file input (the company logo): WebViews open no picker by
    // themselves, so the system's file picker is opened here and its
    // answer handed back to the page.
    private var pendingFiles: ValueCallback<Array<Uri>>? = null
    private val pickFiles = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        pendingFiles?.onReceiveValue(
            WebChromeClient.FileChooserParams.parseResult(result.resultCode, result.data)
        )
        pendingFiles = null
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // The header and the window behind it wear the company colour.
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(Color.TRANSPARENT)
        )
        web = WebView(this).apply {
            setBackgroundColor(Color.TRANSPARENT)
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            // Pinch to zoom (receipt images, long tables), without the +/- buttons.
            settings.setSupportZoom(true)
            settings.builtInZoomControls = true
            settings.displayZoomControls = false
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            settings.userAgentString += " RelayOperator/" + BuildConfig.VERSION_NAME
            addJavascriptInterface(FileBridge(this@MainActivity), "RelayAndroid")
            lock = AppLock(this@MainActivity, this) { dress() }
            addJavascriptInterface(lock, "RelayAuth")
            addJavascriptInterface(PullToRefresh(), "RelayRefresh")
            webViewClient = PortalClient()
            webChromeClient = PortalChrome()
        }
        CookieManager.getInstance().setAcceptCookie(true)
        refresh = SideSwipeRefresh(this).apply {
            setColorSchemeColors("#E2934D".toColorInt())
            setOnChildScrollUpCallback { _, _ -> web.scrollY > 0 }
            setOnRefreshListener { web.reload() }
            addView(web, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
        }
        offline = offlineView()
        root = FrameLayout(this).apply {
            addView(refresh, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            addView(offline, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
        }
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val bars = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime()
            )
            view.updatePadding(bars.left, bars.top, bars.right, bars.bottom)
            WindowInsetsCompat.CONSUMED
        }
        setContentView(root)
        onBackPressedDispatcher.addCallback(
            this,
            object : OnBackPressedCallback(true) {
                override fun handleOnBackPressed() {
                    if (lockScreen != null) {
                        moveTaskToBack(true)
                    } else if (web.canGoBack()) {
                        web.goBack()
                    } else {
                        finish()
                    }
                }
            }
        )
        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) {
            web.loadUrl(portal.toString())
        }
        if (savedInstanceState == null) UpdateCheck.run(this)
        // A new version a few minutes after a deploy, with the app closed too.
        AutoUpdateWorker.schedule(this)
    }

    private inner class PortalChrome : WebChromeClient() {
        override fun onShowFileChooser(
            view: WebView,
            callback: ValueCallback<Array<Uri>>,
            params: FileChooserParams
        ): Boolean {
            // One picker at a time: an earlier one left open gets no file.
            pendingFiles?.onReceiveValue(null)
            pendingFiles = callback
            return try {
                pickFiles.launch(params.createIntent())
                true
            } catch (error: ActivityNotFoundException) {
                pendingFiles = null
                false
            }
        }
    }

    override fun onStart() {
        super.onStart()
        dress()
        // Away for a while: ask again. A short trip (a call, a copy) doesn't.
        val left = leftAt
        if (left != null && SystemClock.elapsedRealtime() - left >= LOCK_AFTER_MS) {
            proven = false
        }
        leftAt = null
        if (proven) {
            hideLock()
        } else if (lock.mustLock()) {
            showLock()
        } else {
            proven = true
        }
    }

    override fun onStop() {
        leftAt = SystemClock.elapsedRealtime()
        super.onStop()
    }

    private fun showLock() {
        if (lockScreen == null) {
            val screen = LockScreen(this)
            screen.onOpen = { unlock() }
            screen.onPassword = { usePassword() }
            root.addView(screen, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
            lockScreen = screen
        }
        // Hidden from screen readers too until the lock opens.
        web.visibility = View.INVISIBLE
        promptDue = true
    }

    private fun hideLock() {
        lockScreen?.let { root.removeView(it) }
        lockScreen = null
        web.visibility = View.VISIBLE
    }

    private fun unlock() {
        if (!lock.available()) {
            lockScreen?.showProblem()
            return
        }
        lock.ask(R.string.lock_prompt_title) { accepted ->
            if (accepted) {
                proven = true
                hideLock()
            }
        }
    }

    /** The other way in: sign out here, then the portal's own sign-in form. */
    private fun usePassword() {
        lockScreen?.busy()
        web.evaluateJavascript(
            "fetch('/api/v1/auth/logout',{method:'POST',credentials:'same-origin'})",
            null
        )
        web.postDelayed({
            // Removed here too, in case the server could not be reached.
            lock.dropSession()
            proven = true
            hideLock()
            web.loadUrl(portal.toString())
        }, SIGN_OUT_MS)
    }

    /** The window behind the page and the app's own screens, in the last look. */
    private fun dress() {
        val look = Look.read(this)
        window.setBackgroundDrawable(look.brand.toDrawable())
        offline.background = look.page()
        offlineTitle.setTextColor(look.ink)
        offlineBody.setTextColor(look.soft)
        offlineRetry.setTextColor(look.onBrand)
        offlineRetry.background = look.button(14 * resources.displayMetrics.density)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }

    override fun onResume() {
        super.onResume()
        // Back on screen: the page's timers run again and it is told it is
        // visible, so it refreshes once at once.
        web.resumeTimers()
        web.onResume()
        SelfInstaller.foreground = true
        UpdateCheck.runAgain(this)
        // The fingerprint prompt comes up by itself; the button is for trying again.
        if (promptDue) {
            promptDue = false
            unlock()
        }
    }

    override fun onPause() {
        // Off screen: without this the page went on refreshing its lists
        // every 30 seconds and animating, all the time the app sat in the
        // background, as if it were open in front of you.
        SelfInstaller.foreground = false
        web.onPause()
        web.pauseTimers()
        super.onPause()
        CookieManager.getInstance().flush()
    }

    private fun offlineView(): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER
        visibility = View.GONE
        val pad = (24 * resources.displayMetrics.density).toInt()
        setPadding(pad, pad, pad, pad)
        addView(
            TextView(context).apply {
                offlineTitle = this
                setText(R.string.offline_title)
                textSize = 22f
                gravity = Gravity.CENTER
            }
        )
        addView(
            TextView(context).apply {
                offlineBody = this
                setText(R.string.offline_body)
                textSize = 16f
                gravity = Gravity.CENTER
                setPadding(0, pad / 2, 0, pad)
            }
        )
        addView(
            Button(context).apply {
                offlineRetry = this
                isAllCaps = false
                stateListAnimator = null
                setText(R.string.retry)
                setOnClickListener {
                    offline.visibility = View.GONE
                    refresh.isRefreshing = true
                    web.reload()
                }
            },
            LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)
        )
    }

    /**
     * The page switches pull to refresh off while its side menu is open, so
     * scrolling the menu up or down never reloads the page under it.
     */
    private inner class PullToRefresh {
        @JavascriptInterface
        fun allow(allowed: Boolean) {
            runOnUiThread { refresh.isEnabled = allowed }
        }
    }

    private fun sameOrigin(a: Uri, b: Uri): Boolean =
        PortalOrigin.same(a.scheme, a.host, a.port, b.scheme, b.host, b.port)

    private inner class PortalClient : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val url = request.url
            // The whole origin, port too: the bridges are only for the portal.
            if (sameOrigin(url, portal)) return false
            // Anything else (help links, mail) opens outside the app.
            try {
                startActivity(Intent(Intent.ACTION_VIEW, url))
            } catch (_: ActivityNotFoundException) {
                Unit
            }
            return true
        }

        override fun onPageFinished(view: WebView, url: String?) {
            refresh.isRefreshing = false
            // A new page starts with its menu closed.
            refresh.isEnabled = true
            // Back online after a check that found no internet: check now.
            if (offline.visibility != View.VISIBLE) UpdateCheck.runAgain(this@MainActivity)
        }

        override fun onReceivedError(
            view: WebView,
            request: WebResourceRequest,
            error: WebResourceError
        ) {
            if (request.isForMainFrame) {
                refresh.isRefreshing = false
                // No network at all reads as "no internet"; anything else as
                // Relay itself not answering.
                val noInternet = error.errorCode == ERROR_HOST_LOOKUP ||
                    error.errorCode == ERROR_CONNECT ||
                    error.errorCode == ERROR_TIMEOUT
                val title = if (noInternet) R.string.no_internet_title else R.string.offline_title
                val body = if (noInternet) R.string.no_internet_body else R.string.offline_body
                offlineTitle.setText(title)
                offlineBody.setText(body)
                offline.visibility = View.VISIBLE
            }
        }
    }

    private companion object {
        const val SIGN_OUT_MS = 1500L

        // For as long as the app's process lives, so that a recreated screen
        // neither asks again nor forgets how long the app was away.
        var proven = false
        var leftAt: Long? = null
    }
}
