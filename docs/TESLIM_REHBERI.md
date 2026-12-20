# Teslim Rehberi (sırayla yapın)

Teslim edilecekler: 1) Rapor, 2) GitHub deposu + Zenodo DOI, 3) Yayındaki web uygulaması.
Raporu en sonda, üç bağlantıyı da aldıktan sonra tekrar üretirsiniz.

## Hazır olanlar
- Rapor: `report/ParselPusula_Rapor.docx` (kapak, bölümler, Ek A: İlan No ve URL tablosu, Ek B, son sayfada veri notu)
- Veri: 300 ilan, 27 öznitelik (`data/public/`)
- Uygulama: `app.py` (Streamlit), model ve katmanlar depoda (toplam yaklaşık 40 MB)

## Adım 1. GitHub deposu
1. github.com'da bir hesap ile **public** depo açın (örnek ad: `parselpusula-corlu`). README ekletmeyin.
2. Proje klasöründe PowerShell açın ve ilk yükleme (Mehmet hesabı):

```powershell
git init
```

```powershell
git add .
```

```powershell
git commit -m "Ilk surum: veri, model ve uygulama"
```

```powershell
git branch -M main
```

```powershell
git remote add origin https://github.com/KULLANICI/parselpusula-corlu.git
```

```powershell
git push -u origin main
```

3. **Üye katkıları:** Depo ayarlarından (Settings > Collaborators) Kezban ve Rüveyda'yı ekleyin. Her biri depoyu kendi bilgisayarına alıp (`git clone`) küçük bir değişikliği (ör. README'ye kendi katkı satırını yazmak) kendi hesabıyla commit'leyip göndermeli. Böylece 3 üyenin de commit'i görünür.
4. `data/raw/` ve `data/private/` `.gitignore` ile dışarıda kalır; URL ve İlan No GitHub'a **çıkmaz** (kural budur). Kontrol: GitHub'da bu klasörleri görmemelisiniz.
5. `config.py` içindeki `GITHUB_URL` satırına depo adresini yazın.

## Adım 2. Uygulamayı yayına alma (Streamlit Community Cloud)
1. share.streamlit.io adresine GitHub hesabıyla girin.
2. New app > depoyu seçin > Branch: `main` > Main file path: `app.py` > Deploy.
3. İlk açılış birkaç dakika sürer. Açılınca adresi (örn. `https://xxxx.streamlit.app`) `config.py` içindeki `APP_URL` satırına yazın.
4. Uygulamayı gizli sekmeden açıp her sayfada başlık, üyeler ve danışman adının göründüğünü kontrol edin.

## Adım 3. Zenodo DOI
1. zenodo.org'a GitHub hesabıyla girin; Hesap > GitHub bölümünden `parselpusula-corlu` deposunu **açık (ON)** yapın.
2. GitHub'da depoda **Releases > Create a new release** ile `v1.0` yayımlayın.
3. Zenodo birkaç dakika içinde kaydı oluşturur. Yazarlar `.zenodo.json` dosyasından gelir (3 üye + danışman notu). Kaydı kontrol edin, yayımlayın.
4. DOI'yi (örn. `10.5281/zenodo.1234567`) `config.py` içindeki `ZENODO_DOI` satırına yazın, README'deki DOI rozetini güncelleyin.
5. Release sonrası değiştirdiğiniz `config.py`/README'yi tekrar commit'leyip gönderin (DOI zaten ilk sürüme bağlıdır, sorun değil).

## Adım 4. Raporu son haline getirme
Üç bağlantıyı `config.py`'ye yazdıktan sonra:

```powershell
./.venv/Scripts/python.exe -W ignore report/build_report.py
```

Çıkan `report/ParselPusula_Rapor.docx` dosyasını Word'de açıp **PDF olarak kaydedin** (Dosya > Farklı Kaydet > PDF). Kapakta 3 üye, öğrenci numaraları, danışman satırı ve 3 bağlantı olmalı.

## Adım 5. Teslim
Hocanın belirttiği yöntemle (okul sistemi/e-posta) şunu gönderin:
- Rapor (PDF veya Word)
- GitHub deposu adresi, Zenodo DOI, yayındaki uygulama adresi (raporda da yazıyor)

## Pazartesi için düzeltme listesi
- URL'ler ilan numarasından üretildi: Ek A'daki 5-10 bağlantıyı açıp doğru ilana gittiğini örnekleyin.
- KAKS, gabari, tapu, kimden: `data/raw/listings_gercek.csv` içinde ilan sayfasına bakarak düzeltin. Hangi satırlar başlıktan, hangileri varsayılan: `data/raw/doldurma_kaynak.csv` (yalnızca sizde, teslimde yok).
- Konumlar şu an mahalle merkezi. Uygulamada **İlan girişi > Mevcut ilanın konumunu düzelt** ile ilanın haritadaki gerçek yerini tıklayın.
- Düzeltmeden sonra: `./.venv/Scripts/python.exe -W ignore scripts/run_all.py`, ardından raporu yeniden üretin. Düzeltmeler tamamlanınca raporun son sayfasındaki veri notunu da güncelleyin.
