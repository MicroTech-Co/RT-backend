# RT Backend

الـ backend لموقع شركة RT، مبني بـ Django REST Framework.
الريبوستري: `git@github.com:MicroTech-Co/RT-backend.git` (جذره هو مجلد `backend/`).

## قواعد التواصل
- الرد على المستخدم دائماً باللغة العربية.

## البنية
```
backend/
├── config/             ← settings.py و urls.py
├── apps/               ← تطبيقات المشروع (تُضاف إلى LOCAL_APPS في settings.py)
├── static/ media/ templates/ locale/
├── .env                ← الإعدادات السرية (غير مرفوع على Git)
├── .env.example
├── requirements.txt
└── manage.py
```

## التقنيات
- Python 3.14، Django 6.1، Django REST Framework
- المصادقة: JWT عبر `djangorestframework-simplejwt`
- توثيق API: `drf-spectacular` على `/api/docs/`
- الإعدادات تُقرأ من `.env` عبر `python-decouple`
- CORS عبر `django-cors-headers`، والفلترة عبر `django-filter`
- قاعدة البيانات: PostgreSQL واحدة (خدمة `db` في Docker على المنفذ 5432) يستخدمها التشغيل المحلي و Docker معاً — شغّلها بـ `docker compose up -d db` قبل `runserver`
- اللغة الافتراضية `ar` مع `en`، والمنطقة الزمنية `Asia/Riyadh`

## الأوامر
تُنفّذ من داخل `backend/`. ملف `manage.py` يعيد تشغيل نفسه تلقائياً ببايثون `venv` إن لم تكن البيئة مفعّلة.
```bash
python manage.py runserver          # تشغيل السيرفر
python manage.py makemigrations     # إنشاء ملفات الترحيل
python manage.py migrate            # تطبيق الترحيلات
python manage.py createsuperuser    # إنشاء حساب مدير
python manage.py check              # فحص المشروع
venv/Scripts/pip install <package>  # تثبيت حزمة (ثم تحديث requirements.txt)
venv/Scripts/pip freeze > requirements.txt
```

## Docker
`docker-compose.yml` يشغّل خدمتين: `db` (PostgreSQL 17) و `web` (Django على المنفذ **8001** لأن 8001 يستخدمه مشروع microtech-website).
- `web` في compose يعمل بـ `runserver` مع ربط الكود (`.:/app`) لإعادة التحميل التلقائي.
- الـ `Dockerfile` افتراضياً يشغّل `gunicorn` (للإنتاج)، و `entrypoint.sh` ينفّذ `migrate` و `collectstatic` عند كل تشغيل.
- ملفات static تُخدم عبر `whitenoise`.
- لا تستخدم الرمز `$` في قيم `.env` لأن compose يفسّره كمتغير.
```bash
docker compose up -d --build                         # تشغيل
docker compose logs -f web                           # السجلات
docker compose exec web python manage.py <command>   # أوامر Django داخل الحاوية
docker compose down                                  # إيقاف (أضف -v لحذف قاعدة البيانات)
```

## الإعداد على جهاز جديد
```bash
python -m venv venv
venv/Scripts/pip install -r requirements.txt
cp .env.example .env    # ثم ضع SECRET_KEY جديداً
docker compose up -d db
python manage.py migrate
```

## الاصطلاحات
- كل تطبيق جديد يُنشأ داخل `apps/`: `python manage.py startapp <name> apps/<name>` ثم ضبط `name = 'apps.<name>'` في `apps.py`.
- الصلاحيات الافتراضية: القراءة للجميع والتعديل للمسجلين (`IsAuthenticatedOrReadOnly`).
- الترقيم الافتراضي 10 عناصر في الصفحة.
- لا تُرفع الملفات: `venv/`، `.env`، `db.sqlite3`، `media/`.
- الطرفية المستخدمة غالباً Git Bash (تفعيل البيئة: `source venv/Scripts/activate`).
