import os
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


def token_required(roles=None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            auth = request.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return jsonify({"error": "Token JWT requerido"}), 401
            token = auth.split(" ", 1)[1]
            try:
                payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
                if roles and payload.get("rol") not in roles:
                    return jsonify({"error": "Permisos insuficientes"}), 403
                request.user = payload
            except jwt.ExpiredSignatureError:
                return jsonify({"error": "Token expirado"}), 401
            except jwt.InvalidTokenError:
                return jsonify({"error": "Token inválido"}), 401
            return f(*args, **kwargs)
        return wrapper
    return decorator


# -------------------- CATEGORÍAS --------------------
@app.get("/api/categorias")
@token_required()
def listar_categorias():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM categorias ORDER BY id;")
        return jsonify(cur.fetchall()), 200


@app.post("/api/categorias")
@token_required(roles=["admin"])
def crear_categoria():
    data = request.get_json() or {}
    nombre = (data.get("nombre") or "").strip()
    if not nombre:
        return jsonify({"error": "El nombre es obligatorio"}), 400
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO categorias (nombre, estado) VALUES (%s, TRUE) RETURNING *;",
            (nombre,)
        )
        conn.commit()
        return jsonify(cur.fetchone()), 201


@app.put("/api/categorias/<int:cid>")
@token_required(roles=["admin"])
def actualizar_categoria(cid):
    data = request.get_json() or {}
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """UPDATE categorias
               SET nombre = COALESCE(%s, nombre),
                   estado = COALESCE(%s, estado)
               WHERE id = %s RETURNING *;""",
            (data.get("nombre"), data.get("estado"), cid)
        )
        row = cur.fetchone()
        conn.commit()
        if not row:
            return jsonify({"error": "Categoría no encontrada"}), 404
        return jsonify(row), 200


@app.delete("/api/categorias/<int:cid>")
@token_required(roles=["admin"])
def eliminar_categoria(cid):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE categorias SET estado = FALSE WHERE id = %s RETURNING id;", (cid,))
        row = cur.fetchone()
        conn.commit()
        if not row:
            return jsonify({"error": "Categoría no encontrada"}), 404
        return jsonify({"mensaje": "Categoría desactivada lógicamente", "id": cid}), 200


# -------------------- PRODUCTOS --------------------
@app.get("/api/productos")
@token_required()
def listar_productos():
    solo_activos = request.args.get("activos", "false").lower() == "true"
    with get_conn() as conn, conn.cursor() as cur:
        if solo_activos:
            cur.execute("""
                SELECT p.*, c.nombre AS categoria_nombre
                FROM productos p JOIN categorias c ON p.categoria_id = c.id
                WHERE p.estado = TRUE ORDER BY p.id;
            """)
        else:
            cur.execute("""
                SELECT p.*, c.nombre AS categoria_nombre
                FROM productos p JOIN categorias c ON p.categoria_id = c.id
                ORDER BY p.id;
            """)
        rows = cur.fetchall()
        for r in rows:
            r["precio"] = float(r["precio"])
        return jsonify(rows), 200


@app.post("/api/productos")
@token_required(roles=["admin"])
def crear_producto():
    data = request.get_json() or {}
    nombre = (data.get("nombre") or "").strip()
    categoria_id = data.get("categoria_id")
    precio = data.get("precio")
    if not nombre or not categoria_id or precio is None or float(precio) <= 0:
        return jsonify({"error": "Datos inválidos: nombre, categoria_id y precio > 0 son obligatorios"}), 400
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO productos (categoria_id, nombre, precio, estado)
               VALUES (%s, %s, %s, TRUE) RETURNING *;""",
            (categoria_id, nombre, precio)
        )
        row = cur.fetchone()
        conn.commit()
        row["precio"] = float(row["precio"])
        return jsonify(row), 201


@app.put("/api/productos/<int:pid>")
@token_required(roles=["admin"])
def actualizar_producto(pid):
    data = request.get_json() or {}
    if "precio" in data and float(data["precio"]) <= 0:
        return jsonify({"error": "El precio debe ser mayor a 0"}), 400
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT estado FROM productos WHERE id = %s FOR UPDATE;", (pid,))
        actual = cur.fetchone()
        if not actual:
            return jsonify({"error": "Producto no encontrado"}), 404
        if not actual["estado"] and data.get("estado") is not True:
            return jsonify({"error": "El producto fue eliminado/desactivado y ya no está disponible para actualizar"}), 409

        cur.execute(
            """UPDATE productos
               SET categoria_id = COALESCE(%s, categoria_id),
                   nombre = COALESCE(%s, nombre),
                   precio = COALESCE(%s, precio),
                   estado = COALESCE(%s, estado)
               WHERE id = %s RETURNING *;""",
            (data.get("categoria_id"), data.get("nombre"), data.get("precio"), data.get("estado"), pid)
        )
        row = cur.fetchone()
        conn.commit()
        row["precio"] = float(row["precio"])
        return jsonify(row), 200


@app.delete("/api/productos/<int:pid>")
@token_required(roles=["admin"])
def eliminar_producto(pid):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE productos SET estado = FALSE WHERE id = %s RETURNING id;", (pid,))
        row = cur.fetchone()
        conn.commit()
        if not row:
            return jsonify({"error": "Producto no encontrado"}), 404
        return jsonify({"mensaje": "Producto desactivado lógicamente", "id": pid}), 200


# -------------------- SUCURSALES E INVENTARIO --------------------
@app.get("/api/sucursales")
@token_required()
def listar_sucursales():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM sucursales ORDER BY id;")
        return jsonify(cur.fetchall()), 200


@app.post("/api/sucursales")
@token_required(roles=["admin"])
def crear_sucursal():
    data = request.get_json() or {}
    required = ["nombre", "ciudad", "direccion", "latitud", "longitud"]
    if any(data.get(k) in (None, "") for k in required):
        return jsonify({"error": "Faltan campos obligatorios de la sucursal"}), 400
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO sucursales (nombre, ciudad, direccion, latitud, longitud, estado)
               VALUES (%s, %s, %s, %s, %s, TRUE) RETURNING *;""",
            (data["nombre"], data["ciudad"], data["direccion"], float(data["latitud"]), float(data["longitud"]))
        )
        row = cur.fetchone()
        conn.commit()
        return jsonify(row), 201


@app.put("/api/sucursales/<int:sid>")
@token_required(roles=["admin"])
def actualizar_sucursal(sid):
    data = request.get_json() or {}
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """UPDATE sucursales
               SET nombre = COALESCE(%s, nombre),
                   ciudad = COALESCE(%s, ciudad),
                   direccion = COALESCE(%s, direccion),
                   latitud = COALESCE(%s, latitud),
                   longitud = COALESCE(%s, longitud),
                   estado = COALESCE(%s, estado)
               WHERE id = %s RETURNING *;""",
            (data.get("nombre"), data.get("ciudad"), data.get("direccion"),
             data.get("latitud"), data.get("longitud"), data.get("estado"), sid)
        )
        row = cur.fetchone()
        conn.commit()
        if not row:
            return jsonify({"error": "Sucursal no encontrada"}), 404
        return jsonify(row), 200


@app.delete("/api/sucursales/<int:sid>")
@token_required(roles=["admin"])
def eliminar_sucursal(sid):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("UPDATE sucursales SET estado = FALSE WHERE id = %s RETURNING id;", (sid,))
        row = cur.fetchone()
        conn.commit()
        if not row:
            return jsonify({"error": "Sucursal no encontrada"}), 404
        return jsonify({"mensaje": "Sucursal desactivada lógicamente", "id": sid}), 200


@app.get("/api/sucursales/<int:sid>/inventario")
@token_required()
def inventario_por_sucursal(sid):
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT i.id, i.sucursal_id, i.producto_id, p.nombre AS producto,
                   p.precio, p.estado AS producto_activo, i.stock
            FROM inventarios i
            JOIN productos p ON i.producto_id = p.id
            WHERE i.sucursal_id = %s
            ORDER BY p.id;
        """, (sid,))
        rows = cur.fetchall()
        for r in rows:
            r["precio"] = float(r["precio"])
        return jsonify(rows), 200


@app.post("/api/inventarios")
@token_required(roles=["admin"])
def upsert_inventario():
    data = request.get_json() or {}
    sid = data.get("sucursal_id")
    pid = data.get("producto_id")
    stock = data.get("stock")
    if sid is None or pid is None or stock is None or int(stock) < 0:
        return jsonify({"error": "sucursal_id, producto_id y stock >= 0 son obligatorios"}), 400
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("""
            INSERT INTO inventarios (sucursal_id, producto_id, stock)
            VALUES (%s, %s, %s)
            ON CONFLICT (sucursal_id, producto_id)
            DO UPDATE SET stock = EXCLUDED.stock
            RETURNING *;
        """, (sid, pid, int(stock)))
        row = cur.fetchone()
        conn.commit()
        return jsonify(row), 200


# -------------------- CLIENTES --------------------
@app.get("/api/clientes")
@token_required()
def listar_clientes():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM clientes ORDER BY id;")
        return jsonify(cur.fetchall()), 200


@app.post("/api/clientes")
@token_required()
def crear_cliente():
    data = request.get_json() or {}
    for k in ["cedula", "nombres", "correo", "telefono"]:
        if not (data.get(k) or "").strip():
            return jsonify({"error": f"El campo {k} es obligatorio"}), 400
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO clientes (cedula, nombres, correo, telefono)
               VALUES (%s, %s, %s, %s) RETURNING *;""",
            (data["cedula"].strip(), data["nombres"].strip(), data["correo"].strip(), data["telefono"].strip())
        )
        row = cur.fetchone()
        conn.commit()
        return jsonify(row), 201


@app.put("/api/clientes/<int:clid>")
@token_required()
def actualizar_cliente(clid):
    data = request.get_json() or {}
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """UPDATE clientes
               SET cedula = COALESCE(%s, cedula),
                   nombres = COALESCE(%s, nombres),
                   correo = COALESCE(%s, correo),
                   telefono = COALESCE(%s, telefono)
               WHERE id = %s RETURNING *;""",
            (data.get("cedula"), data.get("nombres"), data.get("correo"), data.get("telefono"), clid)
        )
        row = cur.fetchone()
        conn.commit()
        if not row:
            return jsonify({"error": "Cliente no encontrado"}), 404
        return jsonify(row), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5003, debug=False)