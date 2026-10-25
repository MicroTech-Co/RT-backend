# RT Backend

الـ backend لموقع RT Marketing ولوحة التحكم والأرشيف الآمن، مبني بـ Django REST Framework.
الريبوستري: `git@github.com:MicroTech-Co/RT-backend.git`.

## قواعد التواصل
- الرد على المستخدم دائماً باللغة العربية.
- المشروع يعمل على Docker فقط — لا تُنشئ `venv`.

## البنية
```
RT-backend/
├── config/             ← settings.py و urls.py و celery.py
├── apps/
│   ├── core/           ← صلاحيات، تخزين S3/MinIO، كاش الـ API العام، revalidate، ClamAV، أوامر الإدارة
│   ├── accounts/       ← User (دخول بالإيميل، أدوار، TOTP)، تسجيل الدخول، إدارة الموظفين
│   ├── audit/          ← AuditLog (من عمل شو وإمتى)
│   ├── companies/      ← Company (المحور)
│   ├── archive/        ← Folder, Asset, AssetVariant، الرفع المباشر لـ MinIO، مهام Celery
│   ├── content/        ← Service, TeamMember, Testimonial, Blog, ContactMessage, SiteSettings + الـ API العام
│   └── portfolio/      ← Work, WorkMedia (معرض الأعمال ودراسات الحالة)
├── infra/clamav/       ← إعداد clamd
├── local.sh            ← تشغيل المشروع محلياً
├── docker-compose.yml  ← db, redis, minio, web, worker, beat, clamav (profile: scan)
└── .env / .env.example
```

## التقنيات
- Python 3.14، Django 6.1، DRF، PostgreSQL 17، Redis (كاش + Celery)، MinIO (S3)
- المصادقة: JWT (`simplejwt`) + TOTP إلزامي (`django-otp`، يتحكم فيه `TOTP_REQUIRED`) + قفل بعد 5 محاولات (`django-axes`)
- الترجمة: `django-modeltranslation` — كل نص ظاهر للزوار له `_ar` و `_en`
- توثيق API: `/api/docs/`
- اللغة الافتراضية `ar` مع `en`، والمنطقة الزمنية `Asia/Riyadh`

## الأوامر (Docker)
```bash
./local.sh                 # بناء وتشغيل كل شي (API على http://localhost:8004)
./local.sh up --scan       # مع ClamAV
./local.sh superuser       # إنشاء أدمن
./local.sh logs web        # السجلات
./local.sh makemigrations  # بعد تعديل الموديلات
./local.sh manage <cmd>    # أي أمر manage.py
./local.sh down            # إيقاف
./local.sh reset           # حذف كل البيانات المحلية والبدء من جديد
```
- `web` يعمل بـ `runserver` على المنفذ **8004** مع ربط الكود (`.:/app`).
- `entrypoint.sh` ينفّذ `migrate` و `collectstatic` و `setup_storage` (في حاوية web فقط).
- لا تستخدم الرمز `$` في قيم `.env`.

## الـ API
- `/api/v1/auth/...` الدخول، OTP، refresh، logout، me، كلمة المرور، إعداد TOTP
- `/api/v1/public/...` الموقع العام (بدون مصادقة، مخزّن في Redis ويُمسح تلقائياً عند أي تعديل)
- باقي `/api/v1/...` لوحة التحكم (الافتراضي `IsStaffMember`: موظف فعّال + TOTP)

## الصلاحيات
- الأدوار: `admin`، `content_manager`، `employee` (انظر الجدول في `apps/core/permissions.py`).
- «إدارة ملفات الشركات» صلاحية نعم/لا واحدة لكل مستخدم (`User.can_manage_files`) تشمل كل الشركات: مشاهدة + رفع + حذف إلى السلة؛ الأدمن دائماً نعم.
- الموظف يضيف الأعمال والمدونة والخدمات والفريق والآراء كمسودات فقط (`DraftContentViewSet`)، ويعدّل/يحذف مسوداته هو فقط؛ النشر والترتيب للأدمن ومدير المحتوى. إرفاق ملفات الأرشيف بعمل يحتاج «إدارة ملفات الشركات».
- الحذف النهائي للأدمن فقط. لا توجد صلاحيات لكل شركة على حدة.
- `DELETE /companies/<id>/purge/` (أدمن): حذف نهائي للشركة مع أعمالها وآراء عملائها ومجلداتها وكل ملفاتها؛ الصفوف فوراً وملفات MinIO عبر Celery بعد الـ commit (`apps/companies/services.py`).
- التحقق دائماً في الـ backend، وكل رفع/تنزيل/حذف/تغيير صلاحية يُسجّل في `AuditLog`.

## الاصطلاحات
- كل تطبيق جديد داخل `apps/` مع `name = 'apps.<name>'` ويُضاف إلى `LOCAL_APPS`.
- ملفات الأرشيف لا تمر عبر Django أبداً: روابط موقّعة (15 دقيقة للتنزيل).
- الحذف ناعم (`deleted_at`) مع سلة 30 يوماً؛ الحذف النهائي للأدمن فقط.
- الترقيم الافتراضي 10 عناصر (`?page_size=` حتى 100)، و cursor للملفات وسجل التدقيق.
- لا تُرفع الملفات: `.env`، `media/`، `staticfiles/`.
