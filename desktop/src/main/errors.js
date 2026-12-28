'use strict';

/**
 * ترجمة أخطاء الشبكة في Chromium إلى رسالة عربية واضحة للموظف.
 * كل خطأ: عنوان قصير + سبب + خطوة عملية يقدر يعملها.
 */
const MESSAGES = {
  ERR_CONNECTION_REFUSED: {
    title: 'تعذّر الاتصال بالسيرفر',
    message: 'السيرفر لا يستجيب على هذا العنوان. قد يكون البرنامج متوقفًا على جهاز السيرفر.',
    hint: 'تأكد أن البرنامج مفتوح على جهاز السيرفر، وأن العنوان في الإعدادات هو نفسه الظاهر على جهاز السيرفر.'
  },
  ERR_CONNECTION_TIMED_OUT: {
    title: 'السيرفر لا يرد',
    message: 'انتهت مدة الانتظار قبل أن يرد جهاز السيرفر.',
    hint: 'تأكد أن جهاز السيرفر يعمل ومتصل بالشبكة، ثم أعد المحاولة.'
  },
  ERR_TIMED_OUT: {
    title: 'السيرفر لا يرد',
    message: 'انتهت مدة الانتظار قبل أن يرد جهاز السيرفر.',
    hint: 'تأكد أن جهاز السيرفر يعمل ومتصل بالشبكة، ثم أعد المحاولة.'
  },
  ERR_NAME_NOT_RESOLVED: {
    title: 'العنوان غير معروف على الشبكة',
    message: 'لا يمكن الوصول إلى اسم السيرفر المكتوب في الإعدادات.',
    hint: 'راجع العنوان مع مسؤول الشبكة، أو اكتب عنوان IP لجهاز السيرفر مباشرة، مثل http://192.168.1.10:8000'
  },
  ERR_ADDRESS_UNREACHABLE: {
    title: 'السيرفر غير متاح على الشبكة',
    message: 'الشبكة لا تصل إلى جهاز السيرفر.',
    hint: 'تأكد أن جهازك وجهاز السيرفر على نفس شبكة المكتب، وأن كابل الشبكة أو الواي فاي يعمل.'
  },
  ERR_INTERNET_DISCONNECTED: {
    title: 'الجهاز غير متصل بالشبكة',
    message: 'لا يوجد اتصال بشبكة المكتب من هذا الجهاز.',
    hint: 'تأكد من كابل الشبكة أو اتصال الواي فاي، ثم أعد المحاولة.'
  },
  ERR_NETWORK_CHANGED: {
    title: 'تغيّر اتصال الشبكة',
    message: 'انقطع اتصال الشبكة أو تغيّر أثناء تحميل البرنامج.',
    hint: 'انتظر ثوانٍ حتى تستقر الشبكة، ثم أعد المحاولة.'
  },
  ERR_CONNECTION_RESET: {
    title: 'انقطع الاتصال بالسيرفر',
    message: 'أغلق جهاز السيرفر الاتصال قبل اكتمال التحميل.',
    hint: 'أعد المحاولة. لو تكرر الخطأ، راجع جهاز السيرفر مع مسؤول الشبكة.'
  },
  ERR_CONNECTION_CLOSED: {
    title: 'انقطع الاتصال بالسيرفر',
    message: 'أغلق جهاز السيرفر الاتصال قبل اكتمال التحميل.',
    hint: 'أعد المحاولة. لو تكرر الخطأ، راجع جهاز السيرفر مع مسؤول الشبكة.'
  },
  ERR_EMPTY_RESPONSE: {
    title: 'رد فارغ من السيرفر',
    message: 'وصل اتصال بالسيرفر لكنه لم يرسل أي صفحة.',
    hint: 'تأكد أن البرنامج يعمل بشكل سليم على جهاز السيرفر، ثم أعد المحاولة.'
  },
  ERR_BLOCKED_BY_RESPONSE: {
    title: 'السيرفر رفض الطلب',
    message: 'السيرفر منع فتح البرنامج من هذا الجهاز.',
    hint: 'راجع إعدادات السيرفر مع مسؤول النظام.'
  },
  ERR_SSL_PROTOCOL_ERROR: {
    title: 'خطأ في شهادة الأمان',
    message: 'تعذّر إنشاء اتصال آمن مع السيرفر.',
    hint: 'لو السيرفر يعمل على الشبكة المحلية بدون شهادة، استخدم عنوانًا يبدأ بـ http://'
  },
  ERR_CERT_AUTHORITY_INVALID: {
    title: 'شهادة السيرفر غير موثوقة',
    message: 'شهادة الأمان الخاصة بالسيرفر غير معتمدة على هذا الجهاز.',
    hint: 'لو السيرفر يعمل على الشبكة المحلية بدون شهادة، استخدم عنوانًا يبدأ بـ http://'
  },
  ERR_INVALID_URL: {
    title: 'العنوان غير صالح',
    message: 'العنوان المكتوب في الإعدادات غير صالح.',
    hint: 'اكتب العنوان بهذا الشكل: http://192.168.1.10:8000'
  },
  ERR_ABORTED: {
    title: 'توقف التحميل',
    message: 'توقف تحميل البرنامج قبل اكتماله.',
    hint: 'أعد المحاولة.'
  },
  NO_CONFIG: {
    title: 'لم يتم ضبط عنوان السيرفر',
    message: 'هذا أول تشغيل للبرنامج على الجهاز. اكتب عنوان جهاز السيرفر على شبكة المكتب.',
    hint: 'مثال: http://192.168.1.10:8000'
  },
  RENDERER_GONE: {
    title: 'توقف عرض البرنامج',
    message: 'توقف جزء العرض داخل البرنامج بشكل غير متوقع.',
    hint: 'أعد المحاولة.'
  }
};

const FALLBACK = {
  title: 'تعذّر فتح البرنامج',
  message: 'حدث خطأ غير متوقع أثناء الاتصال بالسيرفر.',
  hint: 'أعد المحاولة. لو تكرر الخطأ، راجع عنوان السيرفر مع مسؤول الشبكة.'
};

/** يحوّل كود/وصف خطأ Chromium إلى رسالة عربية */
function mapLoadError(errorCode, errorDescription) {
  const description = String(errorDescription || '');
  if (MESSAGES[description]) {
    return Object.assign({ code: description }, MESSAGES[description]);
  }
  // بعض الحالات تصل بالكود الرقمي فقط
  const byCode = {
    '-102': 'ERR_CONNECTION_REFUSED',
    '-118': 'ERR_CONNECTION_TIMED_OUT',
    '-105': 'ERR_NAME_NOT_RESOLVED',
    '-106': 'ERR_INTERNET_DISCONNECTED',
    '-109': 'ERR_ADDRESS_UNREACHABLE',
    '-101': 'ERR_CONNECTION_RESET',
    '-100': 'ERR_CONNECTION_CLOSED',
    '-324': 'ERR_EMPTY_RESPONSE',
    '-21': 'ERR_NETWORK_CHANGED',
    '-7': 'ERR_TIMED_OUT',
    '-300': 'ERR_INVALID_URL'
  };
  const key = byCode[String(errorCode)];
  if (key && MESSAGES[key]) {
    return Object.assign({ code: key }, MESSAGES[key]);
  }
  return Object.assign({ code: description || String(errorCode || '') || 'UNKNOWN' }, FALLBACK);
}

/** يحوّل خطأ اتصال من net.request (اختبار الاتصال) إلى رسالة عربية قصيرة */
function describeNetworkError(err) {
  const raw = String((err && (err.message || err.code)) || err || '');
  for (const key of Object.keys(MESSAGES)) {
    if (raw.includes(key)) {
      return MESSAGES[key].title + ' — ' + MESSAGES[key].message;
    }
  }
  if (/ECONNREFUSED/i.test(raw)) return MESSAGES.ERR_CONNECTION_REFUSED.title + ' — ' + MESSAGES.ERR_CONNECTION_REFUSED.message;
  if (/ENOTFOUND|EAI_AGAIN/i.test(raw)) return MESSAGES.ERR_NAME_NOT_RESOLVED.title + ' — ' + MESSAGES.ERR_NAME_NOT_RESOLVED.message;
  if (/ETIMEDOUT|timed out/i.test(raw)) return MESSAGES.ERR_TIMED_OUT.title + ' — ' + MESSAGES.ERR_TIMED_OUT.message;
  // رسالة عامة مع كود الخطأ التقني بين قوسين لتسهيل التشخيص
  return 'تعذّر الاتصال بالسيرفر.' + (raw ? ' (' + raw + ')' : '');
}

module.exports = { mapLoadError, describeNetworkError, MESSAGES };
