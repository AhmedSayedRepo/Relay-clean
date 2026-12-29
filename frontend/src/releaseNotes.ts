/** What changed in each version, newest first. The portal and the phone apps
 * share one version ("version" in package.json): raise it and add its entry
 * here and in WhatsNew.kt before each release. */
export type ReleaseNote = { version: string; date: string; en: string[]; ar: string[] };

export const releaseNotes: ReleaseNote[] = [
  {
    version: "1.1.6",
    date: "2026-12-28",
    en: [
      "Dashboard motion: review bar, dealt-with warnings, period slide, phone ping.",
      "Show what changed: count-up totals, new and confirmed SMS, synced tick, linked phone.",
      "Let a company's admin set its logo and watermark in Settings.",
      "Keep the new test in English.",
      "Say on the company's card why the platform owner was not removed.",
      "Let the platform owner add and remove themselves in any company.",
      "Give the late bank SMS warning its own colour so its filter chip stays visible.",
    ],
    ar: [
      "Dashboard motion: review bar, dealt-with warnings, period slide, phone ping.",
      "Show what changed: count-up totals, new and confirmed SMS, synced tick, linked phone.",
      "Let a company's admin set its logo and watermark in Settings.",
      "Keep the new test in English.",
      "Say on the company's card why the platform owner was not removed.",
      "Let the platform owner add and remove themselves in any company.",
      "Give the late bank SMS warning its own colour so its filter chip stays visible.",
    ],
  },
  {
    version: "1.1.5",
    date: "2026-12-26",
    en: [
      "Bank SMS page on phones: it no longer scrolls sideways when the SMS phone is not connected.",
    ],
    ar: [
      "صفحة رسائل البنك على الموبايل: مابقتش بتتسحب يمين وشمال لما موبايل الرسائل يبقى مش متصل.",
    ],
  },
  {
    version: "1.1.4",
    date: "2026-12-26",
    en: [
      "Light, dark or auto: choose it in Relay Bank SMS and Relay Receipts.",
      "The language switch in both apps now matches the web console's.",
    ],
    ar: [
      "فاتح أو ليلي أو تلقائي: تقدر تختار في Relay Bank SMS وRelay Receipts.",
      "زرار اللغة في التطبيقين بقى زي اللي في لوحة الويب.",
    ],
  },
  {
    version: "1.1.3",
    date: "2026-12-26",
    en: [
      "A new glass look in your company's colours, in the apps and the web console.",
      "Fingerprint lock in Relay Operator.",
      "Auto turns dark from 7 in the evening to 6 in the morning.",
      "Bank SMS: the catch up and InstaPay buttons are clear, and Sync now sits in its own bar.",
      "Bank SMS table: times, names and amounts stay on one line.",
      "Dark mode: text in the company colour can be read.",
      "The InstaPay notice \"You have received a payment\" counts as money received again.",
      "Bank messages: only money received, each SMS once.",
      "Mashaweer: a company's admin links the fees, the platform owner any company.",
      "Mashaweer: a second link for fees paid by transfer, confirmed by the bank SMS.",
      "Shop bills that only name InstaPay as the payment are hidden.",
    ],
    ar: [
      "شكل زجاجي جديد بألوان شركتك، في التطبيقات ولوحة الويب.",
      "قفل بالبصمة في Relay Operator.",
      "«تلقائي» بيقلب ليلي من ٧ بالليل لـ٦ الصبح.",
      "رسائل البنك: زرارين استرجاع الرسايل وانستاباي بقوا واضحين، و«مزامنة الآن» بقى في شريط لوحده.",
      "جدول رسائل البنك: الوقت والأسماء والمبالغ كل واحد في سطر.",
      "الوضع الليلي: الكتابة بلون الشركة بقت مقروءة.",
      "إشعار انستاباي «You have received a payment» رجع يتحسب فلوس وصلت.",
      "رسائل البنك: الفلوس اللي وصلت بس، وكل رسالة مرة واحدة.",
      "مشاوير: أدمن الشركة يربط الرسوم، وصاحب المنصة يربط أي شركة.",
      "مشاوير: رابط تاني للرسوم المدفوعة بتحويل، وبتتأكد برسالة البنك.",
      "فواتير المحلات اللي فيها اسم انستاباي كطريقة دفع بس بتتخفي.",
    ],
  },
  {
    version: "1.1.2",
    date: "2026-12-22",
    en: [
      "Say why InstaPay did not confirm a bank SMS; plain phone notes.",
      "Card machine (POS) slips leave Review with their own reason.",
    ],
    ar: [
      "بيقولك ليه انستاباي ما أكدش رسالة البنك، وملاحظات الموبايل بكلام بسيط.",
      "إيصالات مكنة POS بتخرج من المراجعة بسببها.",
    ],
  },
  {
    version: "1.1.1",
    date: "2026-12-21",
    en: [
      "Phones report every update attempt and Android's reason; Operator shows a refused install.",
    ],
    ar: [
      "الموبايلات بتبلّغ عن كل محاولة تحديث وسبب أندرويد، وRelay Operator بيبيّن لو التثبيت اترفض.",
    ],
  },
  {
    version: "1.1.0",
    date: "2026-12-21",
    en: [
      "An Android release deploys the server by itself, so the phones always see the new version.",
      "The phones start updating a minute after a deploy, and check for a new version every 2 minutes while awake.",
    ],
    ar: [
      "الـ Android release بيعمل deploy للسيرفر لوحده، فالتليفونات دايمًا بتشوف النسخة الجديدة.",
      "التليفونات بتبدأ تحدّث نفسها بعد الـ deploy بدقيقة، وبتسأل على النسخة الجديدة كل دقيقتين وهي صاحية.",
    ],
  },
  {
    version: "1.0.9",
    date: "2026-12-21",
    en: [
      "Phones stay connected while asleep: wake alarm every 15 minutes, bank SMS sent on arrival.",
      "Sign-up request emails in Relay's look; request card fits a phone.",
      "Landing popup: fix the broken sign-up form on Arabic phones, fit it on screen.",
      "Landing: shop sign-up as a popup on the page.",
      "Landing page: shops can request access.",
      "Dashboard Rejected card, no 'Unique' label, and the connection strip's future part.",
      "Phone connection log on the bank SMS page, and an alert for every disconnection.",
      "Record when and why each bank SMS was late, and warn with a proven fix.",
      "Same payment backed by a bank SMS and an InstaPay notice waits in Review.",
      "Auto-confirm: total − fee with piasters, and IPN bank screens' \"القيمة\", tried against their exact bank SMS.",
      "Android release: an empty version goes up by itself when already released.",
    ],
    ar: [
      "Phones stay connected while asleep: wake alarm every 15 minutes, bank SMS sent on arrival.",
      "Sign-up request emails in Relay's look; request card fits a phone.",
      "Landing popup: fix the broken sign-up form on Arabic phones, fit it on screen.",
      "Landing: shop sign-up as a popup on the page.",
      "Landing page: shops can request access.",
      "Dashboard Rejected card, no 'Unique' label, and the connection strip's future part.",
      "Phone connection log on the bank SMS page, and an alert for every disconnection.",
      "Record when and why each bank SMS was late, and warn with a proven fix.",
      "Same payment backed by a bank SMS and an InstaPay notice waits in Review.",
      "Auto-confirm: total − fee with piasters, and IPN bank screens' \"القيمة\", tried against their exact bank SMS.",
      "Android release: an empty version goes up by itself when already released.",
    ],
  },
  {
    version: "1.0.8",
    date: "2026-12-13",
    en: [
      "Typing on a phone: the bottom tab bar hides while the keyboard is open, so it no longer covers the field you type in.",
      "In the staff phone app, the connect-code field and Connect button stay above the keyboard.",
    ],
    ar: [
      "الكتابة على الموبايل: شريط التابات اللي تحت بيستخبى وانت بتكتب، فمبقاش بيغطي الخانة اللي بتكتب فيها.",
      "في تطبيق الموبايل بتاع الموظفين، خانة كود الربط وزرار Connect بيفضلوا فوق الكيبورد.",
    ],
  },
  {
    version: "1.0.7",
    date: "2026-12-13",
    en: [
      "The phone apps update themselves a few minutes after a new version is out: nothing to tap on Android 12 and later.",
      "After an update, the phone apps ask only for a permission that is really missing; InstaPay's reader reconnects by itself.",
      "Bank SMS that end with a warning such as \"never share your OTP or PIN\" reach Relay again.",
      "Reset and invite links open their form even in a browser that is already signed in.",
      "The password-reset email has the same look as the invitation, in Arabic and English.",
      "A new password ends older sign-ins at once, and setting a password on the Users page closes open reset links.",
      "Deleting a phone also cancels its enrollment codes and links.",
      "Removing an extra photo folder on the phone also drops its photos still waiting to be sent.",
    ],
    ar: [
      "تطبيقات الموبايل بتحدّث نفسها لوحدها بعد نزول الإصدار الجديد بدقايق: من غير أي ضغطة على أندرويد 12 وأحدث.",
      "بعد التحديث، تطبيقات الموبايل بتطلب بس الإذن الناقص فعلاً، وقارئ إنستاباي بيرجع يتوصل لوحده.",
      "رسايل البنك اللي في آخرها تحذير زي \"متشاركش كلمة السر أو الـ OTP\" بقت بتوصل Relay تاني.",
      "لينكات استعادة كلمة السر والدعوات بتفتح الفورم بتاعها حتى لو المتصفح عامل دخول.",
      "إيميل استعادة كلمة السر بقى بنفس شكل إيميل الدعوة، بالعربي والإنجليزي.",
      "كلمة السر الجديدة بتقفل أي دخول قديم فوراً، وتغيير كلمة السر من صفحة المستخدمين بيقفل لينكات الاستعادة المفتوحة.",
      "مسح موبايل بيلغي كمان أكواد ولينكات التسجيل بتاعته.",
      "شيل فولدر صور إضافي من الموبايل بيشيل كمان صوره اللي لسه مستنية تتبعت.",
    ],
  },
  {
    version: "1.0.6",
    date: "2026-12-12",
    en: [
      "Relay Bank SMS reads notifications from the real InstaPay app only.",
      "One-time codes and passwords in an SMS never leave the phone.",
      "Turning off SMS or photo sharing in Relay deletes anything still waiting to be sent.",
      "Crash reports sent to the dashboard no longer include any message text.",
      "The portal and the phone apps share one version number, shown at the bottom of the menu.",
      "The side menu scrolls on short screens, so its last items are always within reach.",
      "Phone lists show only to users who can open Devices, Bank SMS or Email settings.",
      "Safer reading of uploaded images on the server (security updates).",
      "Accepting an invite with an existing account now asks for that account's password.",
      "Password-reset emails are sent only from the platform's own email address.",
      "You change your own password from the Account page, where your current password is asked for.",
      "Signing out also ends any copy of that sign-in, on every device.",
    ],
    ar: [
      "Relay Bank SMS بقى يقرا الإشعارات من تطبيق إنستاباي الحقيقي بس.",
      "أكواد التحقق وكلمات السر اللي في الرسايل عمرها ما بتطلع من الموبايل.",
      "لو قفلت مشاركة الرسايل أو الصور في Relay، أي حاجة لسه مستنية تتبعت بتتمسح.",
      "تقارير الأعطال اللي بتروح للوحة مبقاش فيها أي كلام من الرسايل.",
      "البوابة وتطبيقات الموبايل بقى ليهم رقم نسخة واحد، ظاهر في آخر القايمة.",
      "القايمة الجانبية بقت بتسكرول في الشاشات القصيرة، فآخرها دايماً بيبان.",
      "قوايم الموبايلات بتظهر بس للي يقدر يفتح الأجهزة أو رسايل البنك أو إعدادات الإيميل.",
      "قراية الصور المرفوعة على السيرفر بقت أأمن (تحديثات أمان).",
      "قبول دعوة بحساب موجود بقى بيطلب كلمة سر الحساب ده.",
      "إيميلات استعادة كلمة السر بتتبعت من إيميل المنصة بس.",
      "كلمة السر بتاعتك بتتغيّر من صفحة الحساب، وهناك بتتسأل عن كلمة السر الحالية.",
      "تسجيل الخروج بيقفل كمان أي نسخة من الدخول ده، على أي جهاز.",
    ],
  },
  {
    version: "0.9.0",
    date: "2026-11-22",
    en: [
      "Shifts: close a shift, filter the dashboard by shift, and get its report by email in your portal language.",
      "Admins can allow or block each page and action for each user.",
      "Copies of a receipt wait in Review beside the first one, with a side-by-side compare.",
      "Blurry photos of a phone screen are zoomed and read again; unreadable photos go to Review.",
      "Each bank SMS shows whether the bank SMS, the InstaPay notification, or both proved the transfer.",
    ],
    ar: [
      "الورديات: اقفل الوردية، فلتر لوحة التحكم بالوردية، ووصلك تقريرها على الإيميل بلغة البوابة.",
      "الأدمن يقدر يسمح أو يمنع كل صفحة وكل إجراء لكل مستخدم.",
      "النسخ المكررة بتستنى في المراجعة جنب الإيصال الأول، مع مقارنة جنب بعض.",
      "صور شاشة الموبايل المهزوزة بتتكبّر وتتقري تاني، واللي مش مقروء بيروح للمراجعة.",
      "كل رسالة بنك بتوضح اللي أثبت التحويل: رسالة البنك، إشعار انستاباي، أو الاتنين.",
    ],
  },
  {
    version: "0.8.0",
    date: "2026-11-16",
    en: [
      "Receipts are confirmed when an incoming bank SMS with the same amount arrives the same day.",
      "Low-quality WhatsApp receipts are now read; payment requests are rejected and labelled.",
      "Photos that are not receipts are hidden from Transactions, Review and the dashboard.",
      "Transactions and Review use the same dates as the dashboard (when the image reached the phone), with time filters and newest first.",
      "Suggested reference, amount, sender and recipient are shown until confirmed.",
      "New setting: who receipts must be sent to (Email settings page).",
      "This 'What's new' window after each update.",
    ],
    ar: [
      "الإيصال بيتأكد لما توصل رسالة بنك واردة بنفس المبلغ في نفس اليوم.",
      "إيصالات الواتساب الضعيفة بقت بتتقري، وطلبات الدفع بتترفض وعليها علامة.",
      "الصور اللي مش إيصالات بتستخبى من المعاملات والمراجعة والداشبورد.",
      "المعاملات والمراجعة بقت بنفس تواريخ الداشبورد (وقت وصول الصورة للموبايل)، وفيها فلتر الوقت والأحدث الأول.",
      "المرجع والمبلغ والمرسل والمستلم المقترحين بيظهروا لحد ما يتأكدوا.",
      "إعداد جديد: الإيصالات لازم تتبعت لمين (صفحة إعدادات الإيميل).",
      "شاشة «الجديد» دي بعد كل تحديث.",
    ],
  },
];

const SEEN_KEY = "relay.whatsNewSeen";

export function seenVersion(): string | null {
  try { return window.localStorage.getItem(SEEN_KEY); } catch { return null; }
}

export function markSeen(version: string): void {
  try { window.localStorage.setItem(SEEN_KEY, version); } catch { /* storage off: show again next time */ }
}
