"""Job templates (قالب‌های شغلی) — the per-trade profiles of a Business.

A template decides which modules a business uses, the words its UI
speaks, what its invoice looks like, and the starter catalog it
begins with. Templates are product definitions, so they live in code
and are versioned with the app; a Business stores only its template
key plus an optional module override.

The invoice profile is what makes trades differ in practice:
``vehicle`` toggles the vehicle block on the invoice form, and
``extras`` declares trade-specific fields (restaurant table number,
fuel liters/nozzle, …) that the form renders and stores in the
invoice's ``custom_fields`` JSON. ``catalog`` is the starter list of
services/items seeded into the business (idempotently, by title).

Modules split in two: the ones the product already has (the
mohaseb-pro base) and the ERP roadmap modules. A template may declare
roadmap modules today so the data model, the API and the UI shell can
already see the shape of the business; each module itself lands in
its own phase (accounting → phase 1, inventory/sales/purchase →
phase 2, HR/payroll → phase 3, tax/assets → phase 4).
"""

# Modules the base product already provides.
BASE_MODULES = (
    'invoices', 'customers', 'services', 'expenses', 'cheques',
    'reports', 'chat', 'staff', 'settings', 'users', 'backup',
)

# ERP roadmap modules (declared by templates, built phase by phase).
ROADMAP_MODULES = (
    'accounting', 'inventory', 'sales', 'purchase', 'hr', 'payroll',
    'tax', 'assets',
)

ALL_MODULE_KEYS = BASE_MODULES + ROADMAP_MODULES


def _catalog(*titles):
    return [{'title': title, 'default_main_price': 0} for title in titles]


TEMPLATES = {
    'services_repair': {
        'title': 'خدمات و تعمیرات',
        'description': 'تعمیرگاه و خدمات فنی؛ ادامهٔ طبیعی محاسب‌پرو با فاکتور خدمات، خودرو و پورسانت تکنسین.',
        'modules': BASE_MODULES + ('accounting', 'inventory', 'tax'),
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'فاکتور خدمات',
            'item': 'خدمت و قطعه',
        },
        'invoice_profile': {
            'vehicle': True,
            'extras': [],
            'quoted_amount': True,
            'commission': True,
        },
        'catalog': _catalog(
            'تعویض روغن موتور', 'تعمیر موتور', 'جلوبندی و تعلیق',
            'تعویض لنت ترمز', 'دیاگ و عیب‌یابی', 'شارژ گاز کولر',
        ),
    },
    'retail': {
        'title': 'فروشگاه و خرده‌فروشی',
        'description': 'فروش کالامحور با انبار، قیمت فروش و فاکتور سریع فروشگاهی.',
        'modules': (
            'invoices', 'customers', 'services', 'expenses', 'cheques',
            'reports', 'staff', 'settings', 'users', 'backup',
            'accounting', 'inventory', 'sales', 'purchase', 'payroll', 'tax',
        ),
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'فاکتور فروش',
            'item': 'کالا',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [
                {'key': 'sales_channel', 'label': 'کانال فروش', 'type': 'select',
                 'options': ['حضوری', 'تلفنی', 'آنلاین']},
            ],
        },
        'catalog': _catalog(
            'کالای عمومی', 'نوشیدنی', 'خوراکی', 'شوینده و بهداشتی', 'سایر اقلام',
        ),
    },
    'restaurant': {
        'title': 'رستوران و کافه',
        'description': 'فروش روزانه، انبار مواد اولیه و تسویهٔ صندوق.',
        'modules': (
            'invoices', 'customers', 'services', 'expenses', 'cheques',
            'reports', 'staff', 'settings', 'users', 'backup',
            'accounting', 'inventory', 'sales', 'payroll', 'tax',
        ),
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'صورتحساب',
            'item': 'قلم منو / کالا',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [
                {'key': 'table_no', 'label': 'شماره میز', 'type': 'text'},
                {'key': 'order_type', 'label': 'نوع سفارش', 'type': 'select',
                 'options': ['سالن', 'بیرون‌بر', 'پیک']},
            ],
        },
        'catalog': _catalog(
            'چلوکباب کوبیده', 'جوجه‌کباب', 'زرشک‌پلو با مرغ',
            'نوشابه', 'دوغ', 'سالاد فصل',
        ),
    },
    'gas_station': {
        'title': 'پمپ بنزین و جایگاه سوخت',
        'description': 'فروش فرآورده به لیتر، نازل و مخزن؛ فاکتور سوخت با مقدار و شمارهٔ نازل.',
        'modules': (
            'invoices', 'customers', 'services', 'expenses', 'cheques',
            'reports', 'staff', 'settings', 'users', 'backup',
            'accounting', 'inventory', 'tax',
        ),
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'فاکتور فروش سوخت',
            'item': 'فرآورده',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [
                {'key': 'liters', 'label': 'مقدار (لیتر)', 'type': 'number'},
                {'key': 'nozzle', 'label': 'شماره نازل', 'type': 'text'},
                {'key': 'plate', 'label': 'پلاک خودرو', 'type': 'text'},
            ],
        },
        'catalog': _catalog(
            'بنزین معمولی', 'بنزین سوپر', 'گازوئیل', 'گاز طبیعی (CNG)',
            'روغن موتور', 'سایر فرآورده‌ها و خدمات',
        ),
    },
    'trade': {
        'title': 'بازرگانی و پخش',
        'description': 'خرید و فروش عمده، پخش و ویزیتوری با اعتبار مشتری و پورسانت فروش.',
        'modules': BASE_MODULES + (
            'accounting', 'inventory', 'sales', 'purchase', 'payroll', 'tax', 'assets',
        ),
        'terminology': {
            'customer': 'مشتری / عامل فروش',
            'invoice': 'فاکتور فروش',
            'item': 'کالا',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [
                {'key': 'visitor', 'label': 'ویزیتور', 'type': 'text'},
            ],
        },
        'catalog': _catalog('کالای عمومی', 'هزینه حمل و پخش'),
    },
    'manufacturing': {
        'title': 'تولیدی و صنعتی',
        'description': 'کارگاه و تولیدی با انبار مواد و محصول، خرید و فروش و حسابداری کامل؛ ماژول تولید (فرمول ساخت و دستور تولید) به تصمیم مالک حذف شده است.',
        'modules': BASE_MODULES + ROADMAP_MODULES,
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'فاکتور فروش',
            'item': 'کالا / محصول',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [],
        },
        'catalog': _catalog('محصول تولیدی', 'خدمات تولید'),
    },
    'cafe': {
        'title': 'کافی‌شاپ',
        'description': 'منوی نوشیدنی و خوراکی سبک، میز و سفارش بیرون‌بر.',
        'modules': (
            'invoices', 'customers', 'services', 'expenses', 'cheques',
            'reports', 'staff', 'settings', 'users', 'backup',
            'accounting', 'inventory', 'sales', 'payroll', 'tax',
        ),
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'صورتحساب',
            'item': 'قلم منو',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [
                {'key': 'table_no', 'label': 'شماره میز', 'type': 'text'},
                {'key': 'order_type', 'label': 'نوع سفارش', 'type': 'select',
                 'options': ['سالن', 'بیرون‌بر']},
            ],
        },
        'catalog': _catalog(
            'اسپرسو', 'لاته', 'کاپوچینو', 'آمریکانو',
            'کیک روز', 'کروسان', 'آبمیوه طبیعی',
        ),
    },
    'beauty_salon': {
        'title': 'آرایشگاه و سالن زیبایی',
        'description': 'خدمات آرایشی با پورسانت آرایشگر و نوبت‌های روزانه.',
        'modules': BASE_MODULES + ('accounting', 'payroll', 'tax'),
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'فاکتور خدمات',
            'item': 'خدمت',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [
                {'key': 'stylist', 'label': 'آرایشگر', 'type': 'text'},
            ],
        },
        'catalog': _catalog(
            'کوتاهی مو', 'رنگ و مش', 'براشینگ', 'مانیکور',
            'پدیکور', 'اصلاح صورت', 'میکاپ',
        ),
    },
    'clinic': {
        'title': 'کلینیک و مطب',
        'description': 'ویزیت و خدمات درمانی سبک؛ فاکتور با نام پزشک و نوع خدمت.',
        'modules': BASE_MODULES + ('accounting', 'payroll', 'tax'),
        'terminology': {
            'customer': 'مراجعه‌کننده',
            'invoice': 'صورتحساب',
            'item': 'خدمت',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [
                {'key': 'doctor', 'label': 'پزشک / درمانگر', 'type': 'text'},
                {'key': 'visit_type', 'label': 'نوع مراجعه', 'type': 'select',
                 'options': ['ویزیت', 'پیگیری', 'خدمات']},
            ],
        },
        'catalog': _catalog(
            'ویزیت عمومی', 'ویزیت تخصصی', 'تزریقات', 'پانسمان',
            'نوار قلب', 'سونوگرافی', 'فیزیوتراپی (جلسه)',
        ),
    },
    'carwash': {
        'title': 'کارواش',
        'description': 'شست‌وشوی خودرو با پلاک و نوع شست‌وشو روی فاکتور.',
        'modules': BASE_MODULES + ('accounting', 'tax'),
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'فاکتور خدمات',
            'item': 'خدمت',
        },
        'invoice_profile': {
            'vehicle': True,
            'extras': [
                {'key': 'wash_type', 'label': 'نوع شست‌وشو', 'type': 'select',
                 'options': ['معمولی', 'ویژه (واکس)', 'نانو', 'صفرشویی']},
            ],
        },
        'catalog': _catalog(
            'شست‌وشوی بدنه', 'شست‌وشوی کامل', 'واکس و پولیش',
            'صفرشویی داخل', 'شست‌وشوی موتور', 'نانو سرامیک',
        ),
    },
    'education': {
        'title': 'آموزشگاه و آموزش',
        'description': 'شهریهٔ دوره و کلاس؛ فاکتور با نام دوره و ترم.',
        'modules': BASE_MODULES + ('accounting', 'payroll', 'tax'),
        'terminology': {
            'customer': 'هنرجو / دانش‌پذیر',
            'invoice': 'فاکتور شهریه',
            'item': 'دوره',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [
                {'key': 'course', 'label': 'نام دوره', 'type': 'text'},
                {'key': 'term', 'label': 'ترم', 'type': 'text'},
            ],
        },
        'catalog': _catalog(
            'دوره زبان انگلیسی', 'دوره کامپیوتر', 'کلاس تقویتی ریاضی',
            'دوره موسیقی', 'دوره نقاشی', 'مشاوره تحصیلی',
        ),
    },
    'general': {
        'title': 'خدمات عمومی',
        'description': 'پروفایل سادهٔ خدماتی برای کسب‌وکارهایی که قالب اختصاصی ندارند.',
        'modules': BASE_MODULES + ('accounting', 'tax'),
        'terminology': {
            'customer': 'مشتری',
            'invoice': 'فاکتور',
            'item': 'خدمت',
        },
        'invoice_profile': {
            'vehicle': False,
            'extras': [],
            'quoted_amount': True,
            'commission': True,
        },
        'catalog': _catalog('خدمت عمومی'),
    },
}

TEMPLATE_CHOICES = [(key, spec['title']) for key, spec in TEMPLATES.items()]

# ---------------------------------------------------------------------------
# Sub-templates (زیرقالب‌ها): the concrete trades inside each template.
# A business picks one sub-template of its template; resolution merges
# the sub-template's overrides over the template's spec — modules
# (``modules_remove``/``modules_add``), terminology, invoice profile
# (extras replace the template's when given), catalog seeds, catalog
# profile and category tree. An empty sub-template key means «the
# template itself, generic». This is what personalises the product per
# trade: a supermarket and a mobile shop are both «retail», but their
# modules, invoice fields, wording and starter catalogs differ.
# ---------------------------------------------------------------------------

_NO_INVENTORY = ['inventory']

SUBTEMPLATES = {
    'retail': [
        {'key': 'supermarket', 'title': 'سوپرمارکت و هایپرمارکت',
         'catalog': _catalog('کالای عمومی', 'نوشیدنی', 'لبنیات', 'خوراکی', 'شوینده و بهداشتی', 'تنقلات')},
        {'key': 'grocery', 'title': 'خواربار و مواد غذایی'},
        {'key': 'home_appliances', 'title': 'فروشگاه لوازم خانگی',
         'catalog': _catalog('یخچال و فریزر', 'ماشین لباسشویی', 'اجاق گاز', 'جاروبرقی', 'تلویزیون', 'لوازم آشپزخانه')},
        {'key': 'electronics_mobile', 'title': 'موبایل و لوازم الکترونیک',
         'catalog': _catalog('گوشی موبایل', 'تبلت', 'لپ‌تاپ', 'هدفون و هندزفری', 'شارژر و کابل', 'لوازم جانبی موبایل')},
        {'key': 'clothing', 'title': 'پوشاک',
         'catalog': _catalog('پوشاک مردانه', 'پوشاک زنانه', 'پوشاک بچگانه', 'مانتو و پالتو', 'شلوار', 'پیراهن')},
        {'key': 'shoes_bags', 'title': 'کیف و کفش'},
        {'key': 'cosmetics', 'title': 'آرایشی و بهداشتی',
         'catalog': _catalog('لوازم آرایشی', 'عطر و ادکلن', 'مراقبت پوست', 'مراقبت مو', 'بهداشت شخصی')},
        {'key': 'protein', 'title': 'پروتئینی (گوشت و مرغ)',
         'catalog': _catalog('گوشت قرمز', 'مرغ', 'ماهی و میگو', 'تخم‌مرغ', 'فرآورده‌های گوشتی')},
        {'key': 'nuts_sweets', 'title': 'آجیل، خشکبار و شیرینی',
         'catalog': _catalog('پسته', 'بادام', 'کشمش', 'شیرینی تر', 'شیرینی خشک', 'شکلات و گز')},
        {'key': 'fruit', 'title': 'میوه و تره‌بار'},
        {'key': 'stationery_books', 'title': 'کتاب و لوازم‌التحریر'},
        {'key': 'tools', 'title': 'ابزار و یراق'},
        {'key': 'sports', 'title': 'لوازم ورزشی'},
        {'key': 'toys', 'title': 'اسباب‌بازی'},
        {'key': 'flowers', 'title': 'گل و گیاه'},
        {'key': 'pet', 'title': 'پت‌شاپ (حیوانات خانگی)'},
        {'key': 'watch_optic', 'title': 'ساعت و عینک'},
    ],
    'services_repair': [
        {'key': 'auto_repair', 'title': 'تعمیرگاه خودرو'},
        {'key': 'mobile_repair', 'title': 'تعمیرات موبایل',
         'invoice_profile': {
             'vehicle': False,
             'extras': [
                 {'key': 'device_model', 'label': 'مدل دستگاه', 'type': 'text'},
                 {'key': 'device_serial', 'label': 'سریال / IMEI', 'type': 'text'},
                 {'key': 'issue', 'label': 'شرح خرابی', 'type': 'text'},
             ],
         },
         'catalog': _catalog('تعویض ال‌سی‌دی', 'تعویض باتری', 'تعمیر برد', 'تعویض سوکت شارژ', 'نصب گلس و قاب', 'رفع مشکل نرم‌افزاری')},
        {'key': 'home_appliance_repair', 'title': 'تعمیرات لوازم خانگی',
         'invoice_profile': {
             'vehicle': False,
             'extras': [
                 {'key': 'device_type', 'label': 'نوع دستگاه', 'type': 'text'},
                 {'key': 'device_brand', 'label': 'برند', 'type': 'text'},
                 {'key': 'issue', 'label': 'شرح خرابی', 'type': 'text'},
             ],
         },
         'catalog': _catalog('تعمیر یخچال', 'تعمیر ماشین لباسشویی', 'تعمیر کولر گازی', 'تعمیر اجاق گاز', 'سرویس دوره‌ای')},
        {'key': 'oil_service', 'title': 'تعویض روغن و آپارات'},
        {'key': 'body_paint', 'title': 'صافکاری و نقاشی خودرو'},
        {'key': 'hvac', 'title': 'تأسیسات، کولر و پکیج',
         'invoice_profile': {
             'vehicle': False,
             'extras': [
                 {'key': 'device_type', 'label': 'نوع دستگاه', 'type': 'text'},
                 {'key': 'issue', 'label': 'شرح خرابی', 'type': 'text'},
             ],
         }},
        {'key': 'electrical', 'title': 'برق‌کاری ساختمان', 'modules_remove': _NO_INVENTORY},
        {'key': 'plumbing', 'title': 'لوله‌کشی و تأسیسات آب', 'modules_remove': _NO_INVENTORY},
        {'key': 'elevator', 'title': 'آسانسور و پله‌برقی'},
        {'key': 'carpentry', 'title': 'نجاری و کابینت'},
    ],
    'restaurant': [
        {'key': 'traditional', 'title': 'رستوران سنتی'},
        {'key': 'fastfood', 'title': 'فست‌فود',
         'catalog': _catalog('پیتزا', 'برگر', 'ساندویچ گرم', 'ساندویچ سرد', 'سیب‌زمینی سرخ‌کرده', 'نوشابه', 'سالاد')},
        {'key': 'kebab', 'title': 'کبابی و جگرکی'},
        {'key': 'sandwich', 'title': 'ساندویچی'},
        {'key': 'ash', 'title': 'آش، حلیم و دیزی'},
    ],
    'cafe': [
        {'key': 'coffee', 'title': 'کافه و کافی‌شاپ'},
        {'key': 'juice_icecream', 'title': 'آبمیوه و بستنی',
         'catalog': _catalog('آبمیوه طبیعی', 'بستنی سنتی', 'بستنی اسکوپی', 'فالوده', 'معجون', 'شیک')},
        {'key': 'teahouse', 'title': 'چایخانه و قهوه‌خانه سنتی'},
    ],
    'gas_station': [
        {'key': 'petrol', 'title': 'پمپ بنزین'},
        {'key': 'cng', 'title': 'جایگاه CNG'},
        {'key': 'dual', 'title': 'جایگاه دوگانه‌سوز'},
    ],
    'trade': [
        {'key': 'food_wholesale', 'title': 'عمده‌فروشی مواد غذایی'},
        {'key': 'distribution', 'title': 'پخش و توزیع'},
        {'key': 'import_export', 'title': 'بازرگانی (واردات و صادرات)'},
        {'key': 'clothing_wholesale', 'title': 'عمده‌فروشی پوشاک'},
        {'key': 'building_materials', 'title': 'مصالح ساختمانی'},
    ],
    'manufacturing': [
        {'key': 'workshop', 'title': 'کارگاه تولیدی'},
        {'key': 'food_production', 'title': 'تولیدی مواد غذایی'},
        {'key': 'clothing_production', 'title': 'تولیدی پوشاک'},
        {'key': 'print', 'title': 'چاپخانه'},
    ],
    'beauty_salon': [
        {'key': 'women_salon', 'title': 'آرایشگاه و سالن زیبایی زنانه'},
        {'key': 'men_salon', 'title': 'آرایشگاه مردانه'},
        {'key': 'nail_spa', 'title': 'خدمات ناخن و اسپا'},
    ],
    'clinic': [
        {'key': 'doctor_office', 'title': 'مطب پزشکی', 'modules_remove': _NO_INVENTORY},
        {'key': 'dental', 'title': 'دندانپزشکی'},
        {'key': 'beauty_clinic', 'title': 'کلینیک زیبایی و پوست'},
        {'key': 'physiotherapy', 'title': 'فیزیوتراپی', 'modules_remove': _NO_INVENTORY},
        {'key': 'veterinary', 'title': 'دامپزشکی',
         'terminology': {'customer': 'مشتری (صاحب حیوان)'}},
        {'key': 'pharmacy', 'title': 'داروخانه',
         'catalog_profile': {'kind': 'product', 'default_unit': 'عدد'},
         'invoice_profile': {
             'extras': [
                 {'key': 'insurance', 'label': 'بیمه', 'type': 'select',
                  'options': ['آزاد', 'تأمین اجتماعی', 'خدمات درمانی', 'نیروهای مسلح', 'سایر']},
             ],
         },
         'catalog': _catalog('داروی نسخه‌ای', 'داروی بدون نسخه', 'مکمل و ویتامین', 'لوازم بهداشتی', 'تجهیزات پزشکی')},
        {'key': 'laboratory', 'title': 'آزمایشگاه تشخیص طبی', 'modules_remove': _NO_INVENTORY},
    ],
    'carwash': [
        {'key': 'carwash', 'title': 'کارواش'},
        {'key': 'detailing', 'title': 'دیتیلینگ و پولیش خودرو'},
    ],
    'education': [
        {'key': 'language', 'title': 'آموزشگاه زبان', 'modules_remove': _NO_INVENTORY,
         'terminology': {'customer': 'زبان‌آموز / ولی'}},
        {'key': 'konkur', 'title': 'آموزشگاه کنکور و تقویتی', 'modules_remove': _NO_INVENTORY,
         'terminology': {'customer': 'دانش‌آموز / ولی'}},
        {'key': 'music', 'title': 'آموزشگاه موسیقی', 'modules_remove': _NO_INVENTORY},
        {'key': 'kindergarten', 'title': 'مهدکودک و پیش‌دبستانی', 'modules_remove': _NO_INVENTORY,
         'terminology': {'customer': 'والدین'}},
        {'key': 'driving', 'title': 'آموزشگاه رانندگی', 'modules_remove': _NO_INVENTORY},
        {'key': 'gym', 'title': 'باشگاه ورزشی', 'modules_remove': _NO_INVENTORY,
         'terminology': {'customer': 'عضو', 'invoice': 'صورتحساب عضویت', 'item': 'خدمت / اشتراک'},
         'catalog': _catalog('اشتراک ماهانه', 'اشتراک سه‌ماهه', 'اشتراک سالانه', 'جلسهٔ تمرینی', 'برنامهٔ غذایی')},
    ],
    'general': [
        {'key': 'pishkhan', 'title': 'دفتر پیشخوان دولت',
         'invoice_profile': {'payment_cards': True},
         'catalog': _catalog('خدمات ثبت‌احوال', 'خدمات پستی', 'خدمات بانکی', 'ثبت‌نام و استعلام', 'خدمات خودرو')},
        {'key': 'travel_agency', 'title': 'آژانس مسافرتی', 'modules_remove': _NO_INVENTORY},
        {'key': 'real_estate', 'title': 'مشاور املاک', 'modules_remove': _NO_INVENTORY,
         'terminology': {'invoice': 'صورتحساب خدمات'}},
        {'key': 'insurance_agency', 'title': 'نمایندگی بیمه', 'modules_remove': _NO_INVENTORY},
        {'key': 'other', 'title': 'سایر خدمات'},
    ],
}


def get_subtemplate(template_key, sub_key):
    """Sub-template spec, or None for an empty/unknown key."""
    if not sub_key:
        return None
    for spec in SUBTEMPLATES.get(template_key) or []:
        if spec['key'] == sub_key:
            return spec
    return None


def subtemplates_of(template_key):
    return list(SUBTEMPLATES.get(template_key) or [])


def resolved_terminology(key, sub_key=None):
    terminology = dict(get_template(key)['terminology'])
    sub = get_subtemplate(key, sub_key)
    if sub and sub.get('terminology'):
        terminology.update(sub['terminology'])
    return terminology


DEFAULT_TEMPLATE_KEY = 'services_repair'

# Catalog profile per trade — what the business's «کالاها و خدمات»
# catalog IS and which entry-form options it offers. ``kind='product'``
# trades stock physical goods: their catalog is the inventory Product
# list (code/barcode/unit/sale price, stock from purchases), and the
# starter catalog seeds Products. ``kind='service'`` trades sell
# services/menu items: the catalog is Service rows, and the entry form
# shows the commission block and the extra-service toggle only where
# the trade actually works that way (repair shops pay technician
# commission; salons pay operator commission; a restaurant menu item
# has neither). Kept as one mapping so a trade's catalog behaviour is
# reviewable at a glance.
CATALOG_PROFILES = {
    'services_repair': {'kind': 'service', 'commission': True, 'extra_service': True},
    'retail': {'kind': 'product', 'default_unit': 'عدد'},
    'restaurant': {'kind': 'service', 'commission': False, 'extra_service': False},
    'gas_station': {'kind': 'product', 'default_unit': 'لیتر'},
    'trade': {'kind': 'product', 'default_unit': 'عدد'},
    'manufacturing': {'kind': 'product', 'default_unit': 'عدد'},
    'cafe': {'kind': 'service', 'commission': False, 'extra_service': False},
    'beauty_salon': {'kind': 'service', 'commission': True, 'extra_service': False},
    'clinic': {'kind': 'service', 'commission': False, 'extra_service': False},
    'carwash': {'kind': 'service', 'commission': False, 'extra_service': False},
    'education': {'kind': 'service', 'commission': False, 'extra_service': False},
    'general': {'kind': 'service', 'commission': False, 'extra_service': False},
}

_DEFAULT_CATALOG_PROFILE = {'kind': 'service', 'commission': False, 'extra_service': False}


def template_catalog_profile(key, sub_key=None):
    """Catalog profile for *key* (resolved like get_template), with a
    sub-template's override merged over it when one is given."""
    resolved = key if key in TEMPLATES else DEFAULT_TEMPLATE_KEY
    profile = dict(CATALOG_PROFILES.get(resolved) or _DEFAULT_CATALOG_PROFILE)
    sub = get_subtemplate(resolved, sub_key)
    if sub and sub.get('catalog_profile'):
        profile.update(sub['catalog_profile'])
    return {
        'kind': profile.get('kind', 'service'),
        'commission': bool(profile.get('commission', False)),
        'extra_service': bool(profile.get('extra_service', False)),
        'default_unit': profile.get('default_unit') or 'عدد',
    }


def get_template(key):
    """Template spec for *key*, falling back to the default template."""
    return TEMPLATES.get(key) or TEMPLATES[DEFAULT_TEMPLATE_KEY]


def template_modules(key, sub_key=None):
    modules = list(get_template(key)['modules'])
    sub = get_subtemplate(key, sub_key)
    if sub:
        removed = set(sub.get('modules_remove') or [])
        modules = [name for name in modules if name not in removed]
        for name in sub.get('modules_add') or []:
            if name not in modules:
                modules.append(name)
    return modules


def template_invoice_profile(key, sub_key=None):
    """Resolved invoice profile: which optional blocks the invoice
    form/detail show for this (sub-)template. ``quoted_amount`` is the
    per-line «مبلغ استعلامی» (extra_price) and ``commission`` the
    per-line commission workflow — both are mohaseb-pro-era service
    concepts that only the trades which actually work that way see."""
    profile = {
        'vehicle': False,
        'extras': [],
        'quoted_amount': False,
        'commission': False,
    }
    profile.update(get_template(key).get('invoice_profile') or {})
    resolved = key if key in TEMPLATES else DEFAULT_TEMPLATE_KEY
    sub = get_subtemplate(resolved, sub_key)
    if sub and sub.get('invoice_profile'):
        profile.update(sub['invoice_profile'])
    # «کارت مشتری / کارت دفتر» is the government-counter (پیشخوان)
    # payment workflow: only trades whose operators pay on behalf of
    # customers see it on the invoice form.
    if 'payment_cards' not in profile:
        profile['payment_cards'] = resolved in ('services_repair', 'general')
    profile['payment_cards'] = bool(profile['payment_cards'])
    profile['quoted_amount'] = bool(profile.get('quoted_amount'))
    profile['commission'] = bool(profile.get('commission'))
    return profile


# ---------------------------------------------------------------------------
# Role presets per trade (بخش کاربران). A business's members hold one
# role; the role decides which modules of that business the member may
# use. The owner/manager roles see every module the business has;
# functional roles get the slice their job needs. Modules a role does
# not list are closed on the API as well as hidden in the UI — while
# server-side automation (an invoice posting its journal and stock
# movements) keeps working regardless of who issued the invoice.
# ---------------------------------------------------------------------------

_ALL = None  # sentinel: every module the business itself has

ROLE_PRESETS = {
    'product': [
        {'key': 'manager', 'label': 'مدیر', 'description': 'به همهٔ بخش‌های این کسب‌وکار دسترسی دارد و اعضا و تنظیمات آن را مدیریت می‌کند.', 'modules': _ALL},
        {'key': 'accountant', 'label': 'حسابدار', 'description': 'سندها و حسابداری، مالیات، چک‌ها، هزینه‌ها و گزارش‌های مالی؛ موجودی انبار و تنظیمات را نمی‌بیند.', 'modules': [
            'invoices', 'customers', 'accounting', 'tax', 'reports',
            'cheques', 'expenses',
        ]},
        {'key': 'warehouse', 'label': 'انباردار', 'description': 'کالاها، خریدها، موجودی و گردش انبار؛ فاکتور فروش صادر نمی‌کند و حسابداری را نمی‌بیند.', 'modules': [
            'inventory', 'services', 'customers',
        ]},
        {'key': 'seller', 'label': 'فروشنده', 'description': 'فاکتور فروش، مشتری‌ها و چک‌ها؛ حسابداری و موجودی انبار را نمی‌بیند، ولی فروش‌هایش خودکار در انبار و حسابداری ثبت می‌شود.', 'modules': [
            'invoices', 'customers', 'services', 'cheques',
        ]},
        {'key': 'viewer', 'label': 'مشاهده‌گر', 'description': 'فقط مشاهدهٔ فاکتورها، مشتری‌ها و گزارش‌ها؛ هیچ تغییری نمی‌تواند بدهد.', 'modules': [
            'invoices', 'customers', 'reports',
        ]},
    ],
    'service': [
        {'key': 'manager', 'label': 'مدیر', 'description': 'به همهٔ بخش‌های این کسب‌وکار دسترسی دارد و اعضا و تنظیمات آن را مدیریت می‌کند.', 'modules': _ALL},
        {'key': 'accountant', 'label': 'حسابدار', 'description': 'سندها و حسابداری، مالیات، چک‌ها، هزینه‌ها و گزارش‌های مالی؛ خدمات و تنظیمات را مدیریت نمی‌کند.', 'modules': [
            'invoices', 'customers', 'accounting', 'tax', 'reports',
            'cheques', 'expenses',
        ]},
        {'key': 'operator', 'label': 'اپراتور', 'description': 'ثبت سفارش و فاکتور مراجعان، مشتری‌ها، خدمات و چک‌ها؛ حسابداری و گزارش‌های مالی را نمی‌بیند، ولی ثبت‌هایش خودکار سند حسابداری می‌خورد.', 'modules': [
            'invoices', 'customers', 'services', 'cheques',
        ]},
        {'key': 'viewer', 'label': 'مشاهده‌گر', 'description': 'فقط مشاهدهٔ فاکتورها، مشتری‌ها و گزارش‌ها؛ هیچ تغییری نمی‌تواند بدهد.', 'modules': [
            'invoices', 'customers', 'reports',
        ]},
    ],
}


def template_role_presets(key):
    """Role presets for the trade of *key* (by its catalog kind)."""
    kind = template_catalog_profile(key)['kind']
    return ROLE_PRESETS.get(kind) or ROLE_PRESETS['service']


def role_modules(key, role):
    """Module list a *role* grants inside a business of template *key*.

    Returns None for full-access roles (owner/manager) and for unknown
    roles (legacy behaviour: no extra restriction).
    """
    if role in ('owner', 'manager'):
        return None
    for preset in template_role_presets(key):
        if preset['key'] == role:
            return preset['modules']
    return None


def template_income_basis(key):
    """What «درآمد» means for a trade: commission-based trades (دفاتر
    پیشخوان، تعمیرات، آرایشگاه) earn the commission; everyone else
    earns the sale itself."""
    return 'commission' if template_catalog_profile(key)['commission'] else 'sales'


def template_catalog(key, sub_key=None):
    sub = get_subtemplate(key, sub_key)
    if sub and sub.get('catalog'):
        return list(sub['catalog'])
    return list(get_template(key).get('catalog') or [])


# Starter category trees per trade (phase 2.7): a nested mapping of
# category -> subcategories (dict) or leaf names (list). Shops think
# «نوشیدنی‌ها ← نوشابه گازدار ← کوکاکولا» (group, kind, brand); other
# trades get their own shape. Service trades keep it empty — their
# catalog is services, and categories can still be added by hand.
CATEGORY_TREES = {
    'retail': {
        'نوشیدنی‌ها': {
            'نوشابه گازدار': ['کوکاکولا', 'پپسی', 'فانتا'],
            'آبمیوه': [],
            'دوغ': [],
            'آب معدنی': [],
            'نوشیدنی انرژی‌زا': [],
        },
        'لبنیات': ['شیر', 'ماست', 'پنیر', 'کره'],
        'تنقلات': ['چیپس و پفک', 'بیسکویت و ویفر', 'شکلات و آبنبات'],
        'مواد غذایی': ['برنج', 'روغن', 'کنسرو و کمپوت'],
        'شوینده و بهداشتی': ['شویندهٔ لباس', 'بهداشت شخصی'],
    },
    'gas_station': {
        'سوخت': ['بنزین', 'گازوئیل', 'گاز مایع و CNG'],
        'روغن و روانکار': {
            'روغن موتور': ['ایرانول', 'بهران'],
            'روغن ترمز': [],
            'ضدیخ': [],
        },
        'لوازم جانبی خودرو': [],
    },
    'restaurant': {
        'غذای اصلی': ['کباب‌ها', 'خورشت‌ها', 'پلو و چلو'],
        'پیش‌غذا و مخلفات': ['سوپ', 'سالاد'],
        'نوشیدنی‌ها': ['نوشابه', 'دوغ', 'چای و دمنوش'],
        'دسر': [],
    },
    'cafe': {
        'نوشیدنی گرم': ['قهوه', 'چای و دمنوش'],
        'نوشیدنی سرد': ['آیس‌کافی', 'آبمیوهٔ طبیعی', 'شیک'],
        'کیک و دسر': [],
    },
    'trade': {
        'مواد غذایی اساسی': ['برنج', 'روغن', 'قند و شکر'],
        'نوشیدنی‌ها': {
            'نوشابه گازدار': ['کوکاکولا', 'پپسی'],
            'آبمیوه': [],
        },
        'شوینده و بهداشتی': [],
    },
    'manufacturing': {
        'مواد اولیه': [],
        'محصول نهایی': [],
        'مواد بسته‌بندی': [],
    },
    'general': {
        'کالاها': [],
        'سایر': [],
    },
}


def template_category_tree(key, sub_key=None):
    sub = get_subtemplate(key, sub_key)
    if sub and sub.get('category_tree'):
        return sub['category_tree']
    return CATEGORY_TREES.get(key) or {}


def templates_payload():
    """Serializable registry for the API (templates endpoint)."""
    return [
        {
            'key': key,
            'title': spec['title'],
            'description': spec['description'],
            'modules': list(spec['modules']),
            'terminology': spec['terminology'],
            'invoice_profile': template_invoice_profile(key),
            'catalog_profile': template_catalog_profile(key),
            'role_presets': template_role_presets(key),
            'catalog': list(spec.get('catalog') or []),
            'subtemplates': [
                {
                    'key': sub['key'],
                    'title': sub['title'],
                    'description': sub.get('description', ''),
                    'modules': template_modules(key, sub['key']),
                    'terminology': resolved_terminology(key, sub['key']),
                    'invoice_profile': template_invoice_profile(key, sub['key']),
                    'catalog_profile': template_catalog_profile(key, sub['key']),
                    'catalog': template_catalog(key, sub['key']),
                }
                for sub in subtemplates_of(key)
            ],
        }
        for key, spec in TEMPLATES.items()
    ]
