"""
Serveur central de la maison intelligente.

Routes pour l'ESP32 (Wokwi, via ngrok) :
- GET  /status       -> "ON,72"  (état lampe, vitesse ventilateur en %)
- POST /telemetry    -> reçoit la température du DHT22

Routes pour le dashboard :
- GET  /                  -> page HTML
- GET  /api/state         -> état complet (JSON)
- GET  /api/history       -> historique des températures
- GET  /api/prediction    -> 24 valeurs prédites
- POST /api/chat          -> envoie un message à l'agent LLM

Routes appelées par l'agent (en interne) :
- POST /lamp   { action: "ON"|"OFF" }
- POST /fan    { speed:  0..100 }
"""

from collections import deque
from datetime import datetime
from flask import Flask, jsonify, request, render_template

from predictor import Predictor
from agent import chat as agent_chat

app = Flask(__name__)

# ---------- etat globale ----------
state = {
    "lamp": "OFF",
    "fan": 0,                     # vitesse 0-100
    "temperature": None,          # dernière mesure (°C)
    "updated_at": None,           # timestamp
}
HISTORY_MAX = 288                 # 24 h à un point toutes les 5 min
history = deque(maxlen=HISTORY_MAX)   # liste de {"t": iso, "v": float}

predictor = Predictor()


# ---------- routes ESP32 ----------
@app.route("/status")
def status():
    """L'ESP32 lit cette route. Format texte simple : 'ON,72'."""
    return f"{state['lamp']},{state['fan']}"


@app.route("/telemetry", methods=["POST"])
def telemetry():
    """L'ESP32 poste la température : { "temp": 24.3 }."""
    data = request.get_json(silent=True) or {}
    try:
        temp = float(data["temp"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "champ 'temp' invalide"}), 400

    state["temperature"] = round(temp, 1)
    state["updated_at"] = datetime.now().isoformat(timespec="seconds")
    history.append({"t": state["updated_at"], "v": state["temperature"]})
    return jsonify({"ok": True})


# ---------- routes agent ----------
@app.route("/lamp", methods=["POST"])
def lamp():
    action = (request.get_json(silent=True) or {}).get("action", "").upper()
    if action not in ("ON", "OFF"):
        return jsonify({"error": "action doit être ON ou OFF"}), 400
    state["lamp"] = action
    return jsonify({"lamp": state["lamp"]})


@app.route("/fan", methods=["POST"])
def fan():
    speed = (request.get_json(silent=True) or {}).get("speed")
    try:
        speed = int(speed)
    except (TypeError, ValueError):
        return jsonify({"error": "speed doit être un entier 0-100"}), 400
    state["fan"] = max(0, min(100, speed))
    return jsonify({"fan": state["fan"]})


# ---------- routes dashboard ----------
@app.route("/")
def dashboard():
    return render_template("dashboard.html")


@app.route("/api/state")
def api_state():
    return jsonify(state)


@app.route("/api/history")
def api_history():
    return jsonify(list(history))


@app.route("/api/prediction")
def api_prediction():
    return jsonify(predictor.predict_next_24h(state["temperature"]))


@app.route("/api/chat", methods=["POST"])
def api_chat():
    msg = (request.get_json(silent=True) or {}).get("message", "").strip()
    if not msg:
        return jsonify({"reply": "Message vide."}), 400
    reply = agent_chat(msg)
    return jsonify({"reply": reply, "state": state})


if __name__ == "__main__":
    print("dashboard --> http://localhost:5000/")
    app.run(host="0.0.0.0", port=5000, debug=False)