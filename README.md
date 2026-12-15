# Poultry Guard AI

**An AI and IoT-Driven System for Early Poultry Disease Detection and Farm Management**

Poultry Guard AI is an end-to-end smart poultry farming platform that combines IoT environmental sensing, multi-modal machine learning (environmental telemetry, computer vision, and flock audio analysis), a Retrieval-Augmented Generation (RAG) assistant, and a native Android application to help farmers detect disease risks early, monitor shed conditions in real time, and connect with veterinarians.

---

## Project Links

- **GitHub Repository:** [github.com/sejalsunilsant/Polutry-Guard-AI](https://github.com/sejalsunilsant/Polutry-Guard-AI)
- **Web Application:** [super-moxie-bf2daf.netlify.app](https://super-moxie-bf2daf.netlify.app/)
- **Android Mobile App (APK):** [Download APK via Google Drive](https://drive.google.com/file/d/1GHsyTY5lkA2BzzfRPFejZBVqVig6oWDB/view?usp=sharing)

---

## Key Features

- **Real-Time IoT Telemetry & ThingSpeak Sync:** Continuously collects temperature, humidity, ammonia (NH₃), and acoustic readings via ESP8266/ESP32 sensor nodes and ThingSpeak channels, with automated UTC-aligned daily aggregation and retention cleanup.
- **Multi-Modal Disease Detection & Decision Fusion:**
  - **Environmental Risk Model:** XGBoost classifier analyzing temperature, humidity, and ammonia levels.
  - **Visual Inspection:** PyTorch ResNet-18 classifier (`Fowlpox`, `Infectious Coryza`, `Healthy`) triggered via ESP-CAM uploads to Supabase Storage or direct mobile capture.
  - **Acoustic Distress Detection:** YAMNet embeddings + XGBoost classifier (`Healthy` vs. `Sick`) with acoustic RMS fallback heuristics.
  - **Unified Decision Engine:** Fuses environmental, visual, acoustic, and mortality signals into disease predictions, risk levels (`LOW` / `MEDIUM` / `HIGH`), and actionable biosecurity recommendations.
- **Context-Aware AI Assistant (RAG):** Groq-powered LLM chatbot backed by Qdrant vector retrieval and live farm telemetry classification (`LIVE`, `PREVIOUS`, `UNAVAILABLE`) so guidance reflects actual shed conditions.
- **Farm, Batch & Veterinary Management:** Supports farmer/vet onboarding, batch lifecycle and mortality tracking, automated Firebase Cloud Messaging (FCM) health alerts, veterinary case consultations, and QR/admin device kit provisioning.

---

## Tech Stack Used

### IoT & Hardware
- **Microcontrollers & Camera:** ESP8266, ESP32-CAM (`ESP-CAM`)
- **Sensors:** Temperature & Humidity (DHT11), Ammonia Gas (MQ-137), Sound Sensor (LM393)
- **Telemetry & Messaging:** ThingSpeak REST API, MQTT (`paho-mqtt`)

### Machine Learning & Deep Learning
- **Frameworks & Libraries:** PyTorch (ResNet-18), TensorFlow & TensorFlow Hub (YAMNet), XGBoost, scikit-learn, ONNX Runtime
- **Audio & Data Processing:** `librosa`, `soundfile`, `numpy`, `pandas`, `Pillow`

### Generative AI & RAG
- **LLM Inference:** Groq API (`groq`)
- **Vector Database & Embeddings:** Qdrant (`qdrant-client`), FastEmbed (`fastembed`)

### Backend & Cloud Data
- **Web Framework & Server:** Python 3.12, Flask, Flask-CORS, Gunicorn
- **Database, Auth & Storage:** Supabase (PostgreSQL with Row-Level Security, Supabase Storage `poultry-media`)
- **Push Notifications & Security:** Firebase Admin SDK (FCM), `cryptography` (Fernet Wi-Fi credential encryption)

### Mobile Application (`PoultryGuardAndroid`)
- **Language & UI:** Kotlin, Jetpack Compose (Material 3), Navigation Compose
- **Networking & Realtime:** Retrofit 2, OkHttp 4, Gson, Eclipse Paho MQTT, Kotlin Coroutines
- **Local Storage, Maps & Utilities:** Room Database, MapLibre Native Android SDK, Google Play Services Location, Firebase Cloud Messaging, ZXing QR Code

### DevOps & Deployment
- **Containerization & CI/CD:** Docker (`python:3.12-slim`), Docker Compose, GitHub Actions (`flake8` lint + automated backend test suite)
- **Hosting:** Render / Docker (Backend API & Scheduler), Netlify (Web App)

---

## Repository Structure

```text
Polutry-Guard-AI/
├── farm_ai_backend/             # Flask REST API, ML inference, RAG & background scheduler
│   ├── app.py                   # Flask entrypoint & async background service initialization
│   ├── scheduler.py             # ThingSpeak polling, UTC daily aggregation & retention cleanup
│   ├── gunicorn.conf.py         # Production Gunicorn config (1 worker, 2 threads)
│   ├── Dockerfile               # Production container with pre-cached YAMNet
│   ├── requirements.txt         # Python dependencies
│   ├── Apurva_Model/            # ResNet-18 visual & XGBoost environmental predictors
│   ├── ml/                      # ModelManager, preprocessing, inference adapters & fusion engine
│   ├── rag/                     # Qdrant ingestion, retriever, prompt builder & live context
│   ├── routes/                  # Flask blueprints (auth, batches, ingestion, predictions, chat, admin)
│   ├── services/                # ThingSpeak, AudioPredictor, ImagePipeline watcher & FCM services
│   ├── data/                    # Supabase client, RLS SQL schema (schema.sql) & helpers
│   └── tests/                   # Unit, API, ML, RAG & E2E tests
├── PoultryGuardAndroid/         # Native Kotlin + Jetpack Compose Android application
├── docker-compose.yml           # Multi-container setup (backend-api + telemetry-scheduler)
└── .github/workflows/           # CI/CD pipeline (backend-ci-cd.yml)
```

---

## Getting Started

### 1. Backend (Local Python)

```bash
cd farm_ai_backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Configure a `.env` file in the repository root (or `farm_ai_backend/.env`) with your credentials:
- `SUPABASE_URL`, `SUPABASE_KEY` (and optionally `SUPABASE_SERVICE_ROLE_KEY`)
- `GROQ_API_KEY`, `QDRANT_HOST`, `QDRANT_API_KEY`
- `WIFI_ENCRYPTION_KEY`, `TELEMETRY_RETENTION_DAYS`, `TELEMETRY_POLL_INTERVAL`
- `FIREBASE_SERVICE_ACCOUNT_KEY` (or `serviceAccountKey.json`)

Run the API server (which also starts the background image watcher and telemetry scheduler):

```bash
python app.py
```

Or run the telemetry scheduler standalone:

```bash
python scheduler.py
```

### 2. Backend (Docker Compose)

Runs both `backend-api` (port `5000`) and `telemetry-scheduler`:

```bash
docker-compose up --build
```

### 3. Android App (`PoultryGuardAndroid`)

1. Open `PoultryGuardAndroid/` in Android Studio (JDK 17, `minSdk 26`, `targetSdk 34`).
2. Add `google-services.json` inside `PoultryGuardAndroid/app/` and set `groq.api.key` in `local.properties` if needed.
3. Build and install on an Android device or emulator, or install the prebuilt APK from the link above.

### 4. Running Backend Tests

```bash
python farm_ai_backend/tests/run_all_tests.py
```

Or run targeted mocked unit tests without external network calls:

```bash
python farm_ai_backend/tests/test_telemetry_scheduler.py -v
```

---

## Team

- **Sejal Sant** — Backend, RAG, IoT Integration 
- **Apurva Shinde** — Machine Learning & Deep Learning Models
- **Harshada Suhase** — Application Development
- **Namrata Kshirsagar** — Application Development
