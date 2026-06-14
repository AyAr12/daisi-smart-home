"""
Agent IA pour la maison intelligente.

Reçoit un texte en langage naturel, appelle Ollama (llama3.2) avec
trois outils déclarés, exécute le tool calling et renvoie une réponse
en français à afficher dans le chat du dashboard.

Outils :
- control_lamp(action: "ON" | "OFF")
- control_fan(speed: 0-100)
- get_temperature()  -> dernière mesure de l'ESP32
"""

import json
import requests

OLLAMA = "http://localhost:11434/api/chat"
FLASK = "http://localhost:5000"
MODEL = "llama3.2"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "control_lamp",
            "description": "Allumer ou éteindre la lampe du salon.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["ON", "OFF"],
                        "description": "ON pour allumer, OFF pour éteindre.",
                    }
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "control_fan",
            "description": (
                "Régler la vitesse du ventilateur entre 0 (arrêt) et 100 "
                "(maximum). 'augmente' = +25, 'diminue' = -25, 'éteindre' = 0."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "speed": {
                        "type": "integer",
                        "description": "Vitesse cible en pourcentage (0-100).",
                    }
                },
                "required": ["speed"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_temperature",
            "description": "Lire la dernière température mesurée par le capteur.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

SYSTEM = """Tu es l'assistant d'une maison intelligente.
Tu commandes la lampe et le ventilateur, et tu peux lire la température.

Règles :
- Si l'utilisateur veut allumer/éteindre une lumière -> control_lamp.
- Si l'utilisateur parle du ventilateur, de l'air, de la fraîcheur, du fait
  qu'il a chaud/froid -> control_fan avec une vitesse adaptée.
- Si l'utilisateur demande la température ou l'état -> get_temperature.
- Tu peux enchaîner plusieurs outils si la demande l'exige.
- Réponds toujours en français, en une phrase courte et naturelle."""


# ---------- implémentation des outils ----------
def _tool_control_lamp(action):
    requests.post(f"{FLASK}/lamp", json={"action": action}, timeout=5)
    return f"Lampe {'allumée' if action == 'ON' else 'éteinte'}."


def _tool_control_fan(speed):
    speed = max(0, min(100, int(speed)))
    requests.post(f"{FLASK}/fan", json={"speed": speed}, timeout=5)
    if speed == 0:
        return "Ventilateur arrêté."
    return f"Ventilateur réglé à {speed}%."


def _tool_get_temperature():
    r = requests.get(f"{FLASK}/api/state", timeout=5).json()
    t = r.get("temperature")
    if t is None:
        return "Aucune mesure de température disponible pour le moment."
    return f"Il fait actuellement {t} °C."


TOOL_IMPL = {
    "control_lamp": lambda args: _tool_control_lamp(args["action"]),
    "control_fan": lambda args: _tool_control_fan(args["speed"]),
    "get_temperature": lambda args: _tool_get_temperature(),
}


# ---------- fallback par mots-clés ----------
def _fallback(text: str) -> str | None:
    t = text.lower()
    if any(w in t for w in ["allu", "éclair", "lumière on"]) and "vent" not in t:
        return _tool_control_lamp("ON")
    if any(w in t for w in ["étein", "eteins", "coupe la lumière"]) and "vent" not in t:
        return _tool_control_lamp("OFF")
    if any(w in t for w in ["chaud", "augmente la vent", "plus de vent", "ventile plus"]):
        return _tool_control_fan(75)
    if any(w in t for w in ["froid", "moins de vent", "diminue la vent"]):
        return _tool_control_fan(25)
    if any(w in t for w in ["coupe le vent", "arrête le vent", "stop vent"]):
        return _tool_control_fan(0)
    if any(w in t for w in ["température", "temperature", "il fait combien"]):
        return _tool_get_temperature()
    return None


# ---------- boucle principale ----------
def chat(user_msg: str) -> str:
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user_msg},
    ]

    # Limite à 4 tours pour éviter les boucles infinies
    for _ in range(4):
        try:
            res = requests.post(
                OLLAMA,
                json={
                    "model": MODEL,
                    "messages": messages,
                    "tools": TOOLS,
                    "stream": False,
                    "options": {"temperature": 0},
                },
                timeout=60,
            ).json()
        except requests.RequestException as e:
            fb = _fallback(user_msg)
            return fb or f"Ollama indisponible : {e}"

        msg = res.get("message", {})
        messages.append(msg)

        tool_calls = msg.get("tool_calls")
        if tool_calls:
            for call in tool_calls:
                fn = call["function"]["name"]
                args = call["function"].get("arguments", {})
                if isinstance(args, str):
                    args = json.loads(args)
                impl = TOOL_IMPL.get(fn)
                result = impl(args) if impl else f"Outil inconnu : {fn}"
                messages.append({"role": "tool", "content": result})
            # Boucle : on laisse le modèle formuler une réponse finale
            continue

        # Pas de tool call : on a la réponse texte finale
        content = msg.get("content", "").strip()
        if content:
            return content
        # Si le modèle n'a rien dit, on tente le fallback
        break

    fb = _fallback(user_msg)
    return fb or "Je n'ai pas compris la commande."


# ---------- mode CLI optionnel ----------
if __name__ == "__main__":
    print("Assistant maison intelligente prêt. (quit pour quitter)")
    while True:
        msg = input("Vous: ").strip()
        if msg in ("quit", "q", "exit"):
            break
        print(f"Assistant: {chat(msg)}")