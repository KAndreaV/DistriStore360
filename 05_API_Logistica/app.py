import os
import math
from functools import wraps
from flask import Flask, request, jsonify
from flask_cors import CORS
import psycopg2
from psycopg2.extras import RealDictCursor
import jwt
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

app = Flask(__name__)
CORS(app)
DATABASE_URL = os.getenv("DATABASE_URL")
JWT_SECRET = os.getenv("JWT_SECRET", "DistriStore360_SuperSecret_2026")


def get_conn():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def token_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify({"error": "Token JWT requerido"}), 401
        try:
            jwt.decode(auth.split(" ", 1)[1], JWT_SECRET, algorithms=["HS256"])
        except Exception:
            return jsonify({"error": "Token inválido o expirado"}), 401
        return f(*args, **kwargs)
    return wrapper


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


@app.post("/api/logistica/evaluar")
@token_required
def evaluar_sucursal_cercana():
    data = request.get_json() or {}
    lat_dest = float(data["latitud_destino"])
    lon_dest = float(data["longitud_destino"])
    items = data.get("items", [])  # [{"producto_id": 1, "cantidad": 2}, ...]

    if not items:
        return jsonify({"error": "Debe enviar al menos un producto"}), 400

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM sucursales WHERE estado = TRUE;")
        sucursales = cur.fetchall()

        candidatas = []
        for s in sucursales:
            cumple_todo = True
            for it in items:
                cur.execute(
                    "SELECT stock FROM inventarios WHERE sucursal_id = %s AND producto_id = %s;",
                    (s["id"], it["producto_id"])
                )
                inv = cur.fetchone()
                if not inv or inv["stock"] < int(it["cantidad"]):
                    cumple_todo = False
                    break
            if cumple_todo:
                dist = haversine_km(lat_dest, lon_dest, s["latitud"], s["longitud"])
                candidatas.append({
                    "sucursal_id": s["id"],
                    "nombre": s["nombre"],
                    "ciudad": s["ciudad"],
                    "distancia_km": dist,
                    "costo_envio_estimado": round(2.50 + dist * 0.15, 2)
                })

        if not candidatas:
            return jsonify({"error": "Ninguna sucursal dispone de stock completo para todos los productos"}), 409

        candidatas.sort(key=lambda x: x["distancia_km"])
        return jsonify({"sucursal_asignada": candidatas[0], "alternativas": candidatas}), 200


@app.post("/api/despachos")
@token_required
def crear_despacho():
    data = request.get_json() or {}
    pedido_id = data.get("pedido_id")
    direccion = (data.get("direccion") or "").strip()
    lat_dest = data.get("latitud_destino")
    lon_dest = data.get("longitud_destino")

    if not pedido_id or not direccion or lat_dest is None or lon_dest is None:
        return jsonify({"error": "pedido_id, direccion, latitud_destino y longitud_destino son obligatorios"}), 400

    with get_conn() as conn, conn.cursor() as cur:
        # 1. Verificar que el pedido ya esté FACTURADO
        cur.execute("SELECT id FROM facturas WHERE pedido_id = %s;", (pedido_id,))
        if not cur.fetchone():
            return jsonify({"error": "No se puede despachar: el pedido aún no ha sido facturado"}), 409

        # 2. Verificar despacho duplicado
        cur.execute("SELECT id FROM despachos WHERE pedido_id = %s;", (pedido_id,))
        if cur.fetchone():
            return jsonify({"error": "Este pedido ya tiene un despacho registrado"}), 409

        cur.execute("SELECT distancia_km FROM pedidos WHERE id = %s;", (pedido_id,))
        ped = cur.fetchone()
        costo_envio = round(2.50 + float(ped["distancia_km"]) * 0.15, 2)

        cur.execute("""
            INSERT INTO despachos (pedido_id, direccion, latitud_destino, longitud_destino, costo_envio, estado)
            VALUES (%s, %s, %s, %s, %s, 'EN_RUTA') RETURNING *;
        """, (pedido_id, direccion, float(lat_dest), float(lon_dest), costo_envio))
        despacho = cur.fetchone()
        despacho["costo_envio"] = float(despacho["costo_envio"])

        cur.execute("UPDATE pedidos SET estado = 'DESPACHADO' WHERE id = %s;", (pedido_id,))
        conn.commit()
        return jsonify(despacho), 201


@app.get("/api/despachos/<int:did>")
@token_required
def consultar_despacho(did):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM despachos WHERE id = %s OR pedido_id = %s;", (did, did))
        row = cur.fetchone()
        if not row:
            return jsonify({"error": "Despacho no encontrado"}), 404
        row["costo_envio"] = float(row["costo_envio"])
        return jsonify(row), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5005, debug=False)