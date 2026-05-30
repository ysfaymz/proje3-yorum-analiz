from flask import Flask, request, jsonify, render_template
import ollama
import json
import urllib.request

app = Flask(__name__)

# Bilinen uygulamaların ID'leri
UYGULAMA_IDS = {
    "instagram": "389801252",
    "youtube": "544007664",
    "tiktok": "835599320",
    "twitter": "333903271",
    "x": "333903271",
    "spotify": "324684580",
    "whatsapp": "310633997",
    "netflix": "363590051",
    "telegram": "686449807",
    "facebook": "284882215",
}

def uygulama_id_bul(uygulama_adi):
    adi = uygulama_adi.lower().strip()
    if adi in UYGULAMA_IDS:
        return UYGULAMA_IDS[adi]
    # iTunes Search API ile ara
    arama_url = f"https://itunes.apple.com/search?term={uygulama_adi}&entity=software&limit=1&country=tr"
    try:
        req = urllib.request.Request(arama_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
            if data["resultCount"] > 0:
                return str(data["results"][0]["trackId"])
    except:
        pass
    return None

def yorumlari_cek(uygulama_id):
    url = f"https://itunes.apple.com/tr/rss/customerreviews/id={uygulama_id}/sortBy=mostRecent/json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
            yorumlar = []
            girişler = data.get("feed", {}).get("entry", [])
            for giris in girişler[1:11]:  # İlk entry uygulama bilgisi, atla
                yorum = giris.get("content", {}).get("label", "")
                baslik = giris.get("title", {}).get("label", "")
                puan = giris.get("im:rating", {}).get("label", "")
                if yorum:
                    yorumlar.append({
                        "metin": yorum,
                        "baslik": baslik,
                        "puan": puan
                    })
            return yorumlar
    except Exception as e:
        return []

def yorumu_analiz_et(yorum):
    prompt = f"""
    Aşağıdaki uygulama yorumunu analiz et ve SADECE JSON formatında yanıt ver.

    Yorum: {yorum}

    Sadece şu formatta JSON döndür:
    {{"duygu": "pozitif", "puan": 8, "kategoriler": ["arayüz", "performans"], "ozet": "Tek cümle özet."}}

    Kategoriler şunlardan olabilir: performans, arayüz, fiyat, müşteri hizmetleri, özellikler, güvenlik, bildirimler, genel
    duygu: pozitif, negatif veya nötr
    puan: 1-10
    """

    response = ollama.chat(
        model="llama3.2",
        messages=[{"role": "user", "content": prompt}]
    )

    cevap = response["message"]["content"].strip()
    try:
        if "```" in cevap:
            cevap = cevap.split("```")[1]
            if cevap.startswith("json"):
                cevap = cevap[4:]
        return json.loads(cevap)
    except:
        return {
            "duygu": "nötr",
            "puan": 5,
            "kategoriler": ["genel"],
            "ozet": cevap[:100]
        }

@app.route("/")
def ana_sayfa():
    return render_template("index.html")

@app.route("/ara", methods=["POST"])
def ara():
    uygulama_adi = request.json["uygulama"]
    uygulama_id = uygulama_id_bul(uygulama_adi)
    if not uygulama_id:
        return jsonify({"hata": "Uygulama bulunamadı!"}), 404
    return jsonify({"id": uygulama_id})

@app.route("/analiz", methods=["POST"])
def analiz():
    uygulama_id = request.json["id"]
    uygulama_adi = request.json["uygulama"]

    yorumlar = yorumlari_cek(uygulama_id)
    if not yorumlar:
        return jsonify({"hata": "Yorum bulunamadı veya App Store'a erişilemiyor."}), 400

    sonuclar = []
    for y in yorumlar:
        ai_analiz = yorumu_analiz_et(y["metin"])
        ai_analiz["yorum"] = y["metin"]
        ai_analiz["baslik"] = y["baslik"]
        ai_analiz["appstore_puan"] = y["puan"]
        sonuclar.append(ai_analiz)

    toplam = len(sonuclar)
    pozitif = sum(1 for s in sonuclar if s["duygu"] == "pozitif")
    negatif = sum(1 for s in sonuclar if s["duygu"] == "negatif")
    notr = toplam - pozitif - negatif
    ort_puan = round(sum(s["puan"] for s in sonuclar) / toplam, 1)

    kategori_sayac = {}
    for s in sonuclar:
        for kat in s["kategoriler"]:
            kategori_sayac[kat] = kategori_sayac.get(kat, 0) + 1

    istatistik = {
        "toplam": toplam,
        "pozitif": pozitif,
        "negatif": negatif,
        "notr": notr,
        "ort_puan": ort_puan,
        "kategoriler": kategori_sayac,
        "uygulama": uygulama_adi
    }

    return jsonify({"sonuclar": sonuclar, "istatistik": istatistik})

if __name__ == "__main__":
    app.run(debug=True, port=5001)