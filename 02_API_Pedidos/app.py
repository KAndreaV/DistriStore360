import os
import sys
import json
import math
import datetime
from decimal import Decimal
from functools import wraps
from flask import Flask, request, jsonify
from flask_cors import CORS
import psycopg2
from psycopg2.extras import RealDictCursor
import jwt
import bcrypt
import requests
from kafka import KafkaProducer
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.getenv("PORT", 5001))
INSTANCE_ID = f"Pedidos-Instancia-{PORT}"

app = Flask(__name__)
CORS(app)

DATABASE_URL = os.getenv("DATABASE_URL")
MONGO_URI = os.getenv("MONGO_URI")
JWT_SECRET = os.getenv("JWT_SECRET", "DistriStore360_SuperSecret_2026")
KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "127.0.0.1:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "pedidos-confirmados")
SOAP_URL = os.getenv("SOAP_URL", "http://127.0.0.1:5004/soap")


def get_conn():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def publicar_evento_kafka(evento: dict):
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
        request_timeout_ms=4000
    )
    producer.send(KAFKA_TOPIC, value=evento)
    producer.flush()
    producer.close()


def token_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify({"error": "Token JWT requerido"}), 401
        try:
            request.user = jwt.decode(auth.split(" ", 1)[1], JWT_SECRET, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expirado"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Token inválido"}), 401
        return f(*args, **kwargs)
    return wrapper


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


@app.get("/api/health")
def health():
    return jsonify({
        "status": "OK",
        "instancia": INSTANCE_ID,
        "puerto": PORT,
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
    }), 200


@app.post("/api/auth/login")
def login():
    data = request.get_json() or {}
    correo = (data.get("correo") or "").strip()
    password = (data.get("password") or "").encode("utf-8")

    try:
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM usuarios WHERE correo = %s AND estado = TRUE;", (correo,))
            user = cur.fetchone()
    except Exception as e:
        return jsonify({"error": f"Base de datos principal no disponible: {str(e)}"}), 503

    if not user or not bcrypt.checkpw(password, user["password_hash"].encode("utf-8")):
        return jsonify({"error": "Credenciales inválidas"}), 401

    exp = datetime.datetime.utcnow() + datetime.timedelta(hours=8)
    token = jwt.encode(
        {"sub": user["id"], "nombre": user["nombre"], "correo": user["correo"], "rol": user["rol"], "exp": exp},
        JWT_SECRET,
        algorithm="HS256"
    )
    return jsonify({
        "token": token,
        "usuario": {"id": user["id"], "nombre": user["nombre"], "rol": user["rol"]},
        "atendido_por": INSTANCE_ID
    }), 200


@app.post("/api/pedidos")
@token_required
def crear_pedido():
    data = request.get_json() or {}
    cliente_id = data.get("cliente_id")
    lat_dest = data.get("latitud_destino")
    lon_dest = data.get("longitud_destino")
    direccion = (data.get("direccion") or "Destino seleccionado en mapa").strip()
    items = data.get("items", [])

    if not cliente_id or lat_dest is None or lon_dest is None or not items:
        return jsonify({"error": "cliente_id, coordenadas de destino e items son obligatorios"}), 400

    # Validar cantidades positivas
    for it in items:
        if int(it.get("cantidad", 0)) <= 0:
            return jsonify({"error": "Todas las cantidades deben ser mayores a cero"}), 400

    conn = None
    try:
        conn = get_conn()
        conn.autocommit = False
        cur = conn.cursor()

        # 1. Validar productos activos y obtener precios reales desde el servidor
        productos_info = {}
        for it in items:
            pid = int(it["producto_id"])
            cur.execute("SELECT id, nombre, precio, estado FROM productos WHERE id = %s;", (pid,))
            prod = cur.fetchone()
            if not prod or not prod["estado"]:
                conn.rollback()
                return jsonify({"error": f"Producto {pid} inactivo o inexistente"}), 400
            productos_info[pid] = prod

        # 2. Ordenar sucursales activas por distancia Haversine al destino
        cur.execute("SELECT * FROM sucursales WHERE estado = TRUE;")
        sucursales = cur.fetchall()
        for s in sucursales:
            s["distancia_km"] = haversine_km(float(lat_dest), float(lon_dest), s["latitud"], s["longitud"])
        sucursales.sort(key=lambda x: x["distancia_km"])

        # 3. Buscar sucursal más cercana y bloquear filas de inventario (FOR UPDATE) para concurrencia
        sucursal_elegida = None
        for s in sucursales:
            # Bloqueo pesimista ordenado por producto_id para evitar deadlocks
            pids = sorted([int(it["producto_id"]) for it in items])
            cur.execute(
                """SELECT producto_id, stock FROM inventarios
                   WHERE sucursal_id = %s AND producto_id = ANY(%s)
                   ORDER BY producto_id FOR UPDATE;""",
                (s["id"], pids)
            )
            inv_map = {r["producto_id"]: r["stock"] for r in cur.fetchall()}

            if all(inv_map.get(int(it["producto_id"]), 0) >= int(it["cantidad"]) for it in items):
                sucursal_elegida = s
                break

        if not sucursal_elegida:
            conn.rollback()
            return jsonify({"error": "Stock insuficiente: ninguna sucursal cubre el pedido completo"}), 409

        # 4. Calcular subtotales/total en servidor y descontar existencias atómicamente
        total_pedido = Decimal("0.00")
        detalles_calc = []
        for it in items:
            pid = int(it["producto_id"])
            cant = int(it["cantidad"])
            precio = Decimal(str(productos_info[pid]["precio"]))
            subtotal = (precio * cant).quantize(Decimal("0.01"))
            total_pedido += subtotal
            detalles_calc.append((pid, cant, precio, subtotal))

            cur.execute(
                """UPDATE inventarios SET stock = stock - %s
                   WHERE sucursal_id = %s AND producto_id = %s AND stock >= %s;""",
                (cant, sucursal_elegida["id"], pid, cant)
            )
            if cur.rowcount != 1:
                conn.rollback()
                return jsonify({"error": "Conflicto de concurrencia: existencias agotadas"}), 409

        cur.execute("""
            INSERT INTO pedidos (cliente_id, sucursal_id, fecha, total, distancia_km, estado)
            VALUES (%s, %s, NOW(), %s, %s, 'PENDIENTE_FACTURA')
            RETURNING id, fecha;
        """, (cliente_id, sucursal_elegida["id"], total_pedido, sucursal_elegida["distancia_km"]))
        nuevo_pedido = cur.fetchone()
        pedido_id = nuevo_pedido["id"]

        for pid, cant, precio, subtotal in detalles_calc:
            cur.execute("""
                INSERT INTO detalle_pedido (pedido_id, producto_id, cantidad, precio, subtotal)
                VALUES (%s, %s, %s, %s, %s);
            """, (pedido_id, pid, cant, precio, subtotal))

        conn.commit()

        # 5. Publicar evento en Apache Kafka ÚNICAMENTE tras confirmar transacción
        evento = {
            "pedido_id": pedido_id,
            "cliente_id": cliente_id,
            "sucursal_id": sucursal_elegida["id"],
            "sucursal_nombre": sucursal_elegida["nombre"],
            "distancia_km": sucursal_elegida["distancia_km"],
            "direccion_destino": direccion,
            "latitud_destino": float(lat_dest),
            "longitud_destino": float(lon_dest),
            "total": float(total_pedido),
            "estado": "PENDIENTE_FACTURA",
            "fecha": str(nuevo_pedido["fecha"]),
            "instancia_origen": INSTANCE_ID
        }
        kafka_ok = True
        try:
            publicar_evento_kafka(evento)
        except Exception:
            kafka_ok = False

        return jsonify({
            "mensaje": "Pedido confirmado exitosamente",
            "pedido_id": pedido_id,
            "sucursal_asignada": sucursal_elegida["nombre"],
            "distancia_km": sucursal_elegida["distancia_km"],
            "total": float(total_pedido),
            "kafka_publicado": kafka_ok,
            "atendido_por": INSTANCE_ID
        }), 201

    except psycopg2.OperationalError:
        if conn:
            conn.rollback()
        return jsonify({"error": "Base de datos principal no disponible. Escrituras bloqueadas."}), 503
    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.post("/api/pedidos/<int:pid>/facturar")
@token_required
def facturar_pedido(pid):
    soap_body = f"""<?xml version="1.0" encoding="UTF-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
               xmlns:tns="http://distristore360.ec/soap/facturacion">
  <soap:Body>
    <tns:EmitirFacturaRequest>
      <pedido_id>{pid}</pedido_id>
    </tns:EmitirFacturaRequest>
  </soap:Body>
</soap:Envelope>"""
    try:
        resp = requests.post(
            SOAP_URL,
            data=soap_body.encode("utf-8"),
            headers={"Content-Type": "text/xml; charset=utf-8"},
            timeout=6
        )
        if resp.status_code != 200:
            return jsonify({
                "error": "El servicio SOAP rechazó o falló la facturación. El pedido sigue pendiente sin re-descontar stock.",
                "detalle_soap": resp.text,
                "atendido_por": INSTANCE_ID
            }), resp.status_code

        return jsonify({
            "mensaje": "Factura XML generada correctamente vía SOAP",
            "pedido_id": pid,
            "respuesta_soap": resp.text,
            "atendido_por": INSTANCE_ID
        }), 200
    except Exception as e:
        return jsonify({
            "error": f"Fallo de conexión con servicio SOAP: {str(e)}. Puede reintentar sin afectar stock.",
            "atendido_por": INSTANCE_ID
        }), 502


@app.get("/api/pedidos")
@token_required
def listar_pedidos():
    try:
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT p.*, c.nombres AS cliente, s.nombre AS sucursal
                FROM pedidos p
                JOIN clientes c ON p.cliente_id = c.id
                JOIN sucursales s ON p.sucursal_id = s.id
                ORDER BY p.id DESC;
            """)
            rows = cur.fetchall()
            for r in rows:
                r["total"] = float(r["total"])
                r["distancia_km"] = float(r["distancia_km"])
            return jsonify({"atendido_por": INSTANCE_ID, "pedidos": rows}), 200
    except Exception:
        return jsonify({"error": "Base principal caída. Consulte /api/historial-replicado"}), 503


@app.get("/api/pedidos/<int:pid>")
@token_required
def detalle_pedido(pid):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT p.*, c.nombres AS cliente, c.cedula, s.nombre AS sucursal
            FROM pedidos p
            JOIN clientes c ON p.cliente_id = c.id
            JOIN sucursales s ON p.sucursal_id = s.id
            WHERE p.id = %s;
        """, (pid,))
        pedido = cur.fetchone()
        if not pedido:
            return jsonify({"error": "Pedido no encontrado"}), 404
        pedido["total"] = float(pedido["total"])
        pedido["distancia_km"] = float(pedido["distancia_km"])

        cur.execute("""
            SELECT dp.*, pr.nombre AS producto
            FROM detalle_pedido dp JOIN productos pr ON dp.producto_id = pr.id
            WHERE dp.pedido_id = %s;
        """, (pid,))
        detalles = cur.fetchall()
        for d in detalles:
            d["precio"] = float(d["precio"])
            d["subtotal"] = float(d["subtotal"])

        cur.execute("SELECT * FROM facturas WHERE pedido_id = %s;", (pid,))
        factura = cur.fetchone()
        if factura:
            factura["subtotal"] = float(factura["subtotal"])
            factura["impuesto"] = float(factura["impuesto"])
            factura["total"] = float(factura["total"])

        cur.execute("SELECT * FROM despachos WHERE pedido_id = %s;", (pid,))
        despacho = cur.fetchone()
        if despacho:
            despacho["costo_envio"] = float(despacho["costo_envio"])

        return jsonify({
            "atendido_por": INSTANCE_ID,
            "pedido": pedido,
            "detalles": detalles,
            "factura": factura,
            "despacho": despacho
        }), 200


@app.get("/api/historial-replicado")
@token_required
def historial_mongodb():
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=4000)
        db = client["distristore360"]
        docs = list(db["historial_pedidos"].find({}, {"_id": 0}).sort("pedido_id", -1))
        return jsonify({"modo": "SOLO_LECTURA_MONGODB_ATLAS", "historial": docs}), 200
    except Exception as e:
        return jsonify({"error": f"Error consultando MongoDB Atlas: {str(e)}"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=False)