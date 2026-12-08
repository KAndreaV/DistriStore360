import os
import json
from kafka import KafkaConsumer
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "127.0.0.1:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "pedidos-confirmados")
MONGO_URI = os.getenv("MONGO_URI")

mongo_client = MongoClient(MONGO_URI)
coleccion = mongo_client["distristore360"]["historial_pedidos"]
coleccion.create_index("pedido_id", unique=True)

consumer = KafkaConsumer(
    KAFKA_TOPIC,
    bootstrap_servers=KAFKA_BOOTSTRAP,
    group_id="distristore360-mongo-replicator",
    auto_offset_reset="earliest",
    enable_auto_commit=True,
    value_deserializer=lambda m: json.loads(m.decode("utf-8"))
)

print(f"[Kafka -> MongoDB] Escuchando tópico '{KAFKA_TOPIC}' en {KAFKA_BOOTSTRAP}...")

for mensaje in consumer:
    evento = mensaje.value
    pedido_id = evento.get("pedido_id")
    if not pedido_id:
        continue

    coleccion.update_one(
        {"pedido_id": pedido_id},
        {"$set": evento},
        upsert=True
    )
    print(f"[Replicado] Pedido #{pedido_id} guardado/actualizado en MongoDB Atlas.")