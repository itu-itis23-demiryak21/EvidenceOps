# EvidenceOps – Türkçe demo ve mülakat notları

## Proje amacı

Bir şirketin satın alma, güvenlik, hukuk ve veri politikalarını örnek dokümanlar üzerinden inceleyen; ilgili metni bulan, kaynağını doğrulayan ve gerekirse insan incelemesine gönderen çok aşamalı bir ajan sistemi.

Varsayılan çalışma modu internet/API anahtarı istemez. Bu modda hazır bir LLM modeli çalıştırılmaz: BM25 ile arama yapılır ve gerçek doküman alıntıları seçilir. İsteğe bağlı LLM bağlantısı kurulursa model yalnızca aday alıntı seçer; doğrulama katmanı yine çalışır.

## Windows kurulumu

1. ZIP dosyasını bir klasöre çıkar ve VS Code'da **evidenceops** klasörünü aç.
2. Terminalde:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

PowerShell aktivasyon engellerse sanal ortamın Python'unu direkt çalıştır:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

3. Tarayıcıdan http://127.0.0.1:8000 adresini aç.

## 3 dakikalık demo

- Purchase approvals örneğine tıkla. Kaynaklı cevap ve satır numarasını göster.
- Vendor onboarding örneğini çalıştır. Human review sayfasından gerekçe yazarak onayla.
- Audit trail sayfasında onay ve ajan aşamaları kayıtlarını göster.
- Evaluation lab sayfasında benchmark çalıştır. Sonuçların sadece sentetik küçük veri seti için olduğunu belirt.
- Knowledge base sayfasında kendi test metnini yükle ve ona yönelik soru sor.

## Kodda hangi dosya ne işe yarıyor?

- main.py: FastAPI ve API endpoint'leri.
- agents.py: İstek planlama, retrieval, evidence selection, doğrulama ve onay adımlarının orkestrasyonu.
- retrieval.py: BM25 sıralama algoritması ve basit ilgililik eşiği.
- store.py: SQLite veri tabanı, parçalama ve denetim kayıtları.
- llm.py: İsteğe bağlı LLM sağlayıcı bağlantısı.
- evaluation.py: Beklenen belge ve alıntılara bakarak tekrar üretilebilir benchmark.
- static/: HTML, CSS ve JavaScript paneli.

## Muhtemel mülakat soruları

**1. RAG nedir?** Önce ilgili bağlamı bir bilgi kaynağından getirip ardından bu bağlamla cevap üretmektir. Burada çevrimdışı mod getirilen alıntıları doğrudan gösterir; LLM entegrasyonu isteğe bağlıdır.

**2. BM25 neden kullanıldı?** Küçük bir bilgi tabanında anahtar kelimelerin belge sıklığını ve belge uzunluğunu dikkate alan açıklanabilir bir arama yöntemi olduğu için. Gerçek verilerde embedding tabanlı semantik arama ile birleştirilebilir.

**3. Halüsinasyon nasıl azaltılıyor?** Her seçilen alıntı yalnızca getirilen kaynaklardan biriyle eşleştirilir ve metnin birebir içerildiği kontrol edilir. Bu doğruluk garantisi değildir; modelin ilgisiz fakat gerçek alıntıyı seçmesi mümkündür.

**4. Agentic mimari nerede?** Planner girdiye göre bilgi araması veya inceleme akışını seçer ve bileşik soruyu alt aramalara böler. Uzman bileşenler sırayla veri alır, seçim yapar, doğrular ve gerekirse inceleme kaydı oluşturur. Bu ilk sürüm sınırlı, kural tabanlı orkestrasyondur.

**5. İnsan onayı neden önemli?** Gerçek kurumsal işlemlerde yetkisiz ve hatalı kararlar risklidir. Prototip yalnızca yerel bir onay/reddetme kaydı tutar. Dış sisteme işlem, para transferi, sözleşme imzalama gibi eylemler yapmaz.

**6. Benchmark sonucu ne gösteriyor?** Küçük sentetik veri setindeki önceden belirlenmiş kaynak ve alıntıları bulabilme performansını gösterir. Gerçek dünyadaki genelleme ve güvenlik için daha geniş, bağımsız değerlendirme gerekir.

## GitHub ve CV

Boş bir GitHub repository oluşturup bu klasörün içeriğini yükle. GitHub'da README'nin ana sayfada göründüğünden ve kişisel bilgiler, API anahtarları veya gerçek şirket belgeleri bulunmadığından emin ol.

CV için örnek ifade (projeyi çalıştırıp incelemiş ve katkılarını dürüstçe anlatabilecek hâle geldikten sonra):

**EvidenceOps — Enterprise Agent Workflow Prototype**  
Implemented a source-grounded agent workflow with BM25 retrieval, citation validation, human-in-the-loop review, audit logging, and a synthetic evaluation harness. Built a FastAPI backend, SQLite storage, and an interactive dashboard.

Mülakata hazırlanırken kodu incele, veri setine yeni örnekler ekle, en az bir geliştirmeyi kendin gerçekleştir ve AI destekli geliştirme sürecini sorulursa açıkça anlat.
