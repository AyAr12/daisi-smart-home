"""
Prédiction de température sur 24 h.

Approche :
- Modèle SVR (Support Vector Regression) avec noyau RBF.
- Entraîné sur un cycle journalier synthétique de 30 jours
  (variation sinusoïdale + bruit), représentatif d'un intérieur tempéré.
- Recalibré en ligne : la prédiction est décalée pour coller à la
  dernière mesure réelle reçue de l'ESP32.

API :
    predictor = Predictor()
    predictor.predict_next_24h(last_real_temp)
        -> liste de 24 floats (une valeur par heure à venir)
"""

import numpy as np
from datetime import datetime, timedelta
from sklearn.svm import SVR
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline


class Predictor:
    def __init__(self):
        self.model = self._train_baseline()

    # ---------- entraînement ----------
    def _train_baseline(self):
        """Entraîne un SVR sur 30 jours de données synthétiques."""
        rng = np.random.default_rng(42)
        hours = np.arange(30 * 24)            # 30 jours, pas horaire
        hod = hours % 24                      # heure du jour
        # Température type Casablanca intérieur : moyenne 22 °C, amplitude 4 °C,
        # pic vers 15 h, creux vers 5 h.
        temp = 22 + 4 * np.sin((hod - 9) * np.pi / 12) + rng.normal(0, 0.4, len(hours))

        # Features cycliques (sin, cos) pour éviter la discontinuité 23 h -> 0 h.
        X = np.column_stack([
            np.sin(2 * np.pi * hod / 24),
            np.cos(2 * np.pi * hod / 24),
        ])
        y = temp

        pipe = Pipeline([
            ("scaler", StandardScaler()),
            ("svr", SVR(kernel="rbf", C=10, gamma=0.5, epsilon=0.1)),
        ])
        pipe.fit(X, y)
        return pipe

    # ---------- prédiction ----------
    def _features_for_hour(self, hour_of_day: float):
        return np.array([[
            np.sin(2 * np.pi * hour_of_day / 24),
            np.cos(2 * np.pi * hour_of_day / 24),
        ]])

    def predict_next_24h(self, last_real_temp: float | None = None):
        """
        Renvoie une liste de 24 dicts {time, temp} pour les 24 prochaines
        heures, recalibrée pour démarrer près de la dernière mesure.
        """
        now = datetime.now().replace(minute=0, second=0, microsecond=0)
        future_hours = [now + timedelta(hours=i + 1) for i in range(24)]

        # Prédictions brutes du modèle
        preds = np.array([
            self.model.predict(self._features_for_hour(h.hour))[0]
            for h in future_hours
        ])

        # Recalibration : aligne le début de la courbe sur la dernière mesure.
        if last_real_temp is not None:
            current_pred = self.model.predict(
                self._features_for_hour(now.hour)
            )[0]
            offset = last_real_temp - current_pred
            preds = preds + offset

        return [
            {"time": h.strftime("%H:%M"), "temp": round(float(t), 1)}
            for h, t in zip(future_hours, preds)
        ]