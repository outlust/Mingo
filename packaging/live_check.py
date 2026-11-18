"""Checks the online pieces against the real services (run in CI: the dev sandbox has no internet).

Usage: python packaging/live_check.py
"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from mingo.packages.everyday import everyday  # noqa: E402

weather = everyday.Weather()
for question, town in [("che tempo fa oggi", "Bologna"), ("domani piove?", "Milano"), ("meteo del weekend", "Napoli"),
                       ("che tempo farà questa settimana", "Reggio Emilia"), ("che tempo fa a Parigi", None),
                       ("meteo a San Benedetto del Tronto domani", None),
                       ("piove a Reggio Calabria?", None)]:
    town = everyday.find_city(question) or town
    data = weather.forecast(town)
    print(f"{question!r} ({town}) -> {everyday.describe_weather(data, question, date.today())}")
try:
    weather.forecast("Xyzzyqwerty")
except everyday.WeatherError as exc:
    print("unknown town ->", exc)
