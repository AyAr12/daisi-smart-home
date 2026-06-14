# Daisi Smart Home — IA + IoT

Assistant de maison intelligente : commande la lampe et le ventilateur en
langage naturel, affiche la température en temps réel et prédit les 24 h à
venir.

## Architecture

```
Dashboard  ──HTTP──▶  Flask  ──HTTP/ngrok──▶  ESP32 (Wokwi)  ──▶  LED + Servo
                       │     ◀── telemetry température (DHT22) ──
                       ▼
                     Agent (Ollama llama3.2 + tool calling)
                     │
                     ├─ control_lamp(ON/OFF)
                     ├─ control_fan(0-100)
                     └─ get_temperature()
```

## Fichiers

| Fichier | Rôle |
|---|---|
| `server.py` | Flask : routes ESP32, API dashboard, chat agent |
| `agent.py` | Ollama + 3 outils, fallback par mots-clés |
| `predictor.py` | SVR (RBF) sur cycle journalier, recalibré sur la dernière mesure |
| `templates/dashboard.html` | UI web (Chart.js, chat, contrôles) |
| `wokwi/src/main.cpp` | ESP32 : lit DHT22, pilote LED + servo, poll `/status` |
| `wokwi/diagram.json` | Circuit Wokwi |

## Installation

```bash
pip install -r requirements.txt
ollama pull llama3.2
```

Télécharger **ngrok** sur https://ngrok.com/downloads, créer un compte sur
https://dashboard.ngrok.com puis :
```bash
ngrok config add-authtoken TON_TOKEN
```

## Lancement (2 terminaux)

```bash
# 1
python server.py

# 2
ngrok http --scheme http 5000     # copier l'URL Forwarding
```

Coller l'URL ngrok dans `src/main.cop` à la ligne `SERVER_URL`, puis sur
Wokwi (ou PlatformIO + extension Wokwi) cliquer **Play**.

Ouvrir le dashboard : **http://localhost:5000**

## Circuit ESP32

| Composant | Pin ESP32 |
|---|---|
| LED (lampe) + résistance 220 Ω | D13 |
| Servo (ventilateur) — PWM | D14 |
| DHT22 — data | D15 |

LED et DHT22 → 3.3 V / GND. Servo → VIN / GND.

## Exemples de commandes (chat)

```
allume la lumière
j'ai chaud
mets le ventilateur à 50%
coupe le ventilateur
quelle est la température ?
```