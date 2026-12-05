ASPECTS = {
    "sound_quality": "Kualitas suara",
    "battery": "Baterai",
    "comfort": "Kenyamanan",
    "connectivity": "Konektivitas",
    "microphone": "Mikrofon",
    "anc_transparency": "ANC / transparansi",
    "build_quality": "Kualitas material",
    "controls_app": "Kontrol / aplikasi",
    "price_value": "Harga / value",
    "warranty_support": "Garansi / dukungan",
}
LABELS = ("not_mentioned", "negative", "neutral", "positive", "mixed")

COMMON_ASPECTS = {
    "build_quality": "Kualitas produk dan bahan",
    "durability": "Daya tahan",
    "description_match": "Kesesuaian dengan deskripsi",
    "price_value": "Harga dan nilai",
    "delivery": "Pengiriman dan kemasan",
    "warranty_support": "Pelayanan dan garansi",
}
CATEGORY_ASPECTS = {
    "tws": ASPECTS,
    "laptop": {
        **COMMON_ASPECTS, "performance": "Performa", "battery": "Baterai",
        "screen": "Layar", "keyboard": "Keyboard", "thermals": "Suhu dan kebisingan",
    },
    "pakaian": {
        **COMMON_ASPECTS, "fabric": "Bahan kain", "fit": "Ukuran dan kecocokan",
        "stitching": "Jahitan", "color": "Warna", "comfort": "Kenyamanan",
    },
    "tempat_tidur": {
        **COMMON_ASPECTS, "stability": "Kekokohan dan stabilitas",
        "assembly": "Pemasangan", "dimensions": "Ukuran", "finishing": "Finishing",
        "comfort": "Kenyamanan",
    },
}
CATEGORY_ALIASES = {"baju": "pakaian", "fashion": "pakaian", "dipan": "tempat_tidur", "notebook": "laptop"}


def default_aspects(category):
    return dict(CATEGORY_ASPECTS.get(CATEGORY_ALIASES.get(category, category), COMMON_ASPECTS))


def aspect_prompt(category, name):
    return f"{category} · {name}"
