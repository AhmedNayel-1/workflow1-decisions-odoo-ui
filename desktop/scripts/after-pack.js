'use strict';

/**
 * خطّاف يُنفَّذ بعد تجميع نسخة ويندوز (electron-builder afterPack).
 *
 * السبب: بناء نسخة ويندوز على Linux لا يستطيع استخدام rcedit (يحتاج wine)،
 * لذلك نضبط أيقونة وبيانات النسخة داخل ملف exe باستخدام resedit (JavaScript خالص).
 */

const fs = require('fs');
const path = require('path');
const ResEdit = require('resedit');

const APP_NAME_AR = 'الاتصالات الإدارية';
const COMPANY = 'Ahmed Nayel';
const VERSION = '1.0.0.0';

module.exports = async function afterPack(context) {
  if (context.electronPlatformName !== 'win32') return;

  const appInfo = context.packager.appInfo;
  const exeName = `${appInfo.productFilename}.exe`;
  const exePath = path.join(context.appOutDir, exeName);
  if (!fs.existsSync(exePath)) {
    throw new Error('afterPack: لم يتم العثور على الملف التنفيذي ' + exePath);
  }

  const iconPath = path.join(__dirname, '..', 'build', 'icon.ico');
  const original = fs.readFileSync(exePath);
  const exe = ResEdit.NtExecutable.from(original, { ignoreCert: true });
  const res = ResEdit.NtExecutableResource.from(exe);

  // 1) الأيقونة
  if (fs.existsSync(iconPath)) {
    const iconFile = ResEdit.Data.IconFile.from(fs.readFileSync(iconPath));
    const groups = ResEdit.Resource.IconGroupEntry.fromEntries(res.entries);
    const groupId = groups.length > 0 ? groups[0].id : 1;
    const langs = groups.length > 0 && groups[0].lang ? [groups[0].lang] : [1033];
    for (const lang of langs) {
      ResEdit.Resource.IconGroupEntry.replaceIconsForResource(
        res.entries,
        groupId,
        lang,
        iconFile.icons.map((item) => item.data)
      );
    }
  }

  // 2) بيانات النسخة والاسم الظاهر
  const viList = ResEdit.Resource.VersionInfo.fromEntries(res.entries);
  if (viList.length > 0) {
    const vi = viList[0];
    const langs = vi.getAllLanguagesForStringValues();
    const target = langs && langs.length > 0 ? langs[0] : { lang: 1033, codepage: 1200 };
    vi.setFileVersion(1, 0, 0, 0, target.lang);
    vi.setProductVersion(1, 0, 0, 0, target.lang);
    vi.setStringValues(target, {
      ProductName: APP_NAME_AR,
      FileDescription: APP_NAME_AR + ' — نسخة سطح المكتب',
      CompanyName: COMPANY,
      LegalCopyright: '© 2026 ' + COMPANY,
      OriginalFilename: exeName,
      InternalName: 'AdministrativeCommunications',
      FileVersion: VERSION,
      ProductVersion: VERSION
    });
    vi.outputToResourceEntries(res.entries);
  }

  res.outputResource(exe);
  const modified = Buffer.from(exe.generate());
  fs.writeFileSync(exePath, modified);
  console.log('afterPack: تم ضبط أيقونة وبيانات نسخة ' + exeName);
};
