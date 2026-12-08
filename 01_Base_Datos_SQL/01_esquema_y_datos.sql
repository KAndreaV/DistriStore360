-- DISTRISTORE 360 - Esquema Relacional y Datos Iniciales (PostgreSQL / Supabase)

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Limpieza previa para ejecuciones repetibles
DROP TABLE IF EXISTS despachos CASCADE;
DROP TABLE IF EXISTS facturas CASCADE;
DROP TABLE IF EXISTS detalle_pedido CASCADE;
DROP TABLE IF EXISTS pedidos CASCADE;
DROP TABLE IF EXISTS inventarios CASCADE;
DROP TABLE IF EXISTS productos CASCADE;
DROP TABLE IF EXISTS categorias CASCADE;
DROP TABLE IF EXISTS sucursales CASCADE;
DROP TABLE IF EXISTS clientes CASCADE;
DROP TABLE IF EXISTS usuarios CASCADE;

-- ============================================================================
-- 1. CREACIÓN DE TABLAS Y RESTRICCIONES
-- ============================================================================

CREATE TABLE usuarios (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL,
    correo VARCHAR(150) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    rol VARCHAR(30) NOT NULL CHECK (rol IN ('admin', 'cliente')),
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE categorias (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE productos (
    id SERIAL PRIMARY KEY,
    categoria_id INTEGER NOT NULL REFERENCES categorias(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    nombre VARCHAR(150) NOT NULL,
    precio NUMERIC(10, 2) NOT NULL CHECK (precio > 0),
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE sucursales (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL,
    ciudad VARCHAR(80) NOT NULL,
    direccion VARCHAR(200) NOT NULL,
    latitud DOUBLE PRECISION NOT NULL CHECK (latitud BETWEEN -90 AND 90),
    longitud DOUBLE PRECISION NOT NULL CHECK (longitud BETWEEN -180 AND 180),
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE inventarios (
    id SERIAL PRIMARY KEY,
    sucursal_id INTEGER NOT NULL REFERENCES sucursales(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    producto_id INTEGER NOT NULL REFERENCES productos(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    CONSTRAINT uq_sucursal_producto UNIQUE (sucursal_id, producto_id)
);

CREATE TABLE clientes (
    id SERIAL PRIMARY KEY,
    cedula VARCHAR(13) NOT NULL UNIQUE,
    nombres VARCHAR(150) NOT NULL,
    correo VARCHAR(150) NOT NULL UNIQUE,
    telefono VARCHAR(20) NOT NULL
);

CREATE TABLE pedidos (
    id SERIAL PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    sucursal_id INTEGER NOT NULL REFERENCES sucursales(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    fecha TIMESTAMP NOT NULL DEFAULT NOW(),
    total NUMERIC(12, 2) NOT NULL CHECK (total >= 0),
    distancia_km NUMERIC(10, 2) NOT NULL CHECK (distancia_km >= 0),
    estado VARCHAR(30) NOT NULL DEFAULT 'CONFIRMADO'
        CHECK (estado IN ('PENDIENTE_FACTURA', 'CONFIRMADO', 'FACTURADO', 'DESPACHADO', 'CANCELADO'))
);

CREATE TABLE detalle_pedido (
    id SERIAL PRIMARY KEY,
    pedido_id INTEGER NOT NULL REFERENCES pedidos(id) ON UPDATE CASCADE ON DELETE CASCADE,
    producto_id INTEGER NOT NULL REFERENCES productos(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    precio NUMERIC(10, 2) NOT NULL CHECK (precio > 0),
    subtotal NUMERIC(12, 2) NOT NULL CHECK (subtotal > 0)
);

CREATE TABLE facturas (
    id SERIAL PRIMARY KEY,
    pedido_id INTEGER NOT NULL UNIQUE REFERENCES pedidos(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    numero VARCHAR(30) NOT NULL UNIQUE,
    subtotal NUMERIC(12, 2) NOT NULL CHECK (subtotal >= 0),
    impuesto NUMERIC(12, 2) NOT NULL CHECK (impuesto >= 0),
    total NUMERIC(12, 2) NOT NULL CHECK (total >= 0),
    xml TEXT NOT NULL
);

CREATE TABLE despachos (
    id SERIAL PRIMARY KEY,
    pedido_id INTEGER NOT NULL UNIQUE REFERENCES pedidos(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    direccion VARCHAR(200) NOT NULL,
    latitud_destino DOUBLE PRECISION NOT NULL CHECK (latitud_destino BETWEEN -90 AND 90),
    longitud_destino DOUBLE PRECISION NOT NULL CHECK (longitud_destino BETWEEN -180 AND 180),
    costo_envio NUMERIC(10, 2) NOT NULL CHECK (costo_envio >= 0),
    estado VARCHAR(30) NOT NULL DEFAULT 'EN_RUTA'
        CHECK (estado IN ('PREPARANDO', 'EN_RUTA', 'ENTREGADO'))
);

-- ============================================================================
-- 2. DATOS INICIALES MÍNIMOS REQUERIDOS
-- ============================================================================

-- Usuarios de prueba (Contraseñas encriptadas con bcrypt: admin123 / cliente123)
INSERT INTO usuarios (nombre, correo, password_hash, rol, estado) VALUES
('Administrador DistriStore', 'admin@gmail.com', crypt('admin123', gen_salt('bf')), 'admin', TRUE),
('Cliente Operador', 'cliente@gmail.com', crypt('cliente123', gen_salt('bf')), 'cliente', TRUE);

-- 3 Categorías
INSERT INTO categorias (nombre, estado) VALUES
('Computación y Laptops', TRUE),
('Periféricos y Accesorios', TRUE),
('Redes y Conectividad', TRUE);

-- 12 Productos
INSERT INTO productos (categoria_id, nombre, precio, estado) VALUES
(1, 'Laptop Lenovo ThinkPad E14', 850.00, TRUE),
(1, 'Laptop HP ProBook 450 G10', 920.00, TRUE),
(1, 'Mini PC Intel NUC i5', 540.00, TRUE),
(1, 'Monitor Dell 24 pulgadas FHD', 185.00, TRUE),
(2, 'Teclado Mecánico Logitech MX', 110.00, TRUE),
(2, 'Mouse Inalámbrico Logitech G305', 48.00, TRUE),
(2, 'Audífonos HyperX Cloud II', 89.00, TRUE),
(2, 'Webcam Logitech C920 HD Pro', 75.00, TRUE),
(3, 'Router Wi-Fi 6 TP-Link Archer AX55', 95.00, TRUE),
(3, 'Switch Gigabit 8 Puertos Cisco', 120.00, TRUE),
(3, 'Access Point Ubiquiti UniFi 6 Lite', 135.00, TRUE),
(3, 'Kit Cable UTP Cat6 305m (Edición Limitada)', 160.00, TRUE);

-- 4 Sucursales georreferenciadas (Ecuador)
INSERT INTO sucursales (nombre, ciudad, direccion, latitud, longitud, estado) VALUES
('Sucursal Matriz Ambato', 'Ambato', 'Av. Cevallos y Montalvo, Centro', -1.241667, -78.619722, TRUE),
('Sucursal Norte Quito', 'Quito', 'Av. Amazonas y Naciones Unidas', -0.176125, -78.484642, TRUE),
('Sucursal Puerto Guayaquil', 'Guayaquil', 'Av. 9 de Octubre y Malecón', -2.193889, -79.881389, TRUE),
('Sucursal Sur Cuenca', 'Cuenca', 'Av. Solano y Remigio Crespo', -2.905556, -79.004444, TRUE);

-- Inventarios diferenciados por sucursal
-- Nota: El producto 12 tiene stock = 1 en Ambato para probar concurrencia directa
INSERT INTO inventarios (sucursal_id, producto_id, stock) VALUES
-- Sucursal 1: Ambato (tiene todos los productos; producto 12 con última unidad)
(1, 1, 10), (1, 2, 8), (1, 3, 12), (1, 4, 15),
(1, 5, 20), (1, 6, 25), (1, 7, 14), (1, 8, 18),
(1, 9, 9),  (1, 10, 7), (1, 11, 6), (1, 12, 1),

-- Sucursal 2: Quito (sin stock del producto 2 ni 12)
(2, 1, 6),  (2, 2, 0), (2, 3, 8),  (2, 4, 10),
(2, 5, 15), (2, 6, 20), (2, 7, 9),  (2, 8, 11),
(2, 9, 12), (2, 10, 5), (2, 11, 8), (2, 12, 0),

-- Sucursal 3: Guayaquil (stock alto en computación, sin producto 11)
(3, 1, 14), (3, 2, 11), (3, 3, 5),  (3, 4, 20),
(3, 5, 10), (3, 6, 12), (3, 7, 6),  (3, 8, 9),
(3, 9, 7),  (3, 10, 4), (3, 11, 0), (3, 12, 3),

-- Sucursal 4: Cuenca (stock moderado, sin producto 1)
(4, 1, 0),  (4, 2, 5),  (4, 3, 7),  (4, 4, 12),
(4, 5, 8),  (4, 6, 14), (4, 7, 10), (4, 8, 6),
(4, 9, 5),  (4, 10, 9), (4, 11, 4), (4, 12, 2);

-- 5 Clientes
INSERT INTO clientes (cedula, nombres, correo, telefono) VALUES
('1804567890', 'Carlos Andrés Mena', 'carlos.mena@correo.ec', '0991234567'),
('1712345678', 'María Fernanda Paredes', 'maria.paredes@correo.ec', '0987654321'),
('0923456789', 'José Luis Zambrano', 'jose.zambrano@correo.ec', '0998877665'),
('0103456781', 'Ana Belén Cordero', 'ana.cordero@correo.ec', '0981122334'),
('1805123498', 'Diego Armando Villacís', 'diego.villacis@correo.ec', '0994455667');

-- ============================================================================
-- 3. TRES PEDIDOS DE PRUEBA (CON DETALLE, FACTURA Y DESPACHO)
-- ============================================================================

-- Pedido 1 (Ambato - Facturado y Despachado)
INSERT INTO pedidos (cliente_id, sucursal_id, fecha, total, distancia_km, estado) VALUES
(1, 1, NOW() - INTERVAL '2 days', 960.00, 1.85, 'DESPACHADO');

INSERT INTO detalle_pedido (pedido_id, producto_id, cantidad, precio, subtotal) VALUES
(1, 1, 1, 850.00, 850.00),
(1, 5, 1, 110.00, 110.00);

INSERT INTO facturas (pedido_id, numero, subtotal, impuesto, total, xml) VALUES
(1, 'FAC-001-000000001', 960.00, 144.00, 1104.00,
'<factura><numero>FAC-001-000000001</numero><cliente>Carlos Andrés Mena</cliente><subtotal>960.00</subtotal><impuesto>144.00</impuesto><total>1104.00</total></factura>');

INSERT INTO despachos (pedido_id, direccion, latitud_destino, longitud_destino, costo_envio, estado) VALUES
(1, 'Av. Miraflores y Las Palmas, Ambato', -1.235100, -78.628500, 3.50, 'ENTREGADO');

-- Pedido 2 (Quito - Facturado y en ruta)
INSERT INTO pedidos (cliente_id, sucursal_id, fecha, total, distancia_km, estado) VALUES
(2, 2, NOW() - INTERVAL '1 day', 233.00, 3.40, 'DESPACHADO');

INSERT INTO detalle_pedido (pedido_id, producto_id, cantidad, precio, subtotal) VALUES
(2, 4, 1, 185.00, 185.00),
(2, 6, 1, 48.00, 48.00);

INSERT INTO facturas (pedido_id, numero, subtotal, impuesto, total, xml) VALUES
(2, 'FAC-001-000000002', 233.00, 34.95, 267.95,
'<factura><numero>FAC-001-000000002</numero><cliente>María Fernanda Paredes</cliente><subtotal>233.00</subtotal><impuesto>34.95</impuesto><total>267.95</total></factura>');

INSERT INTO despachos (pedido_id, direccion, latitud_destino, longitud_destino, costo_envio, estado) VALUES
(2, 'Av. República del Salvador y Portugal, Quito', -0.184200, -78.481100, 4.00, 'EN_RUTA');

-- Pedido 3 (Guayaquil - Confirmado pendiente de facturar para probar reintento/facturación)
INSERT INTO pedidos (cliente_id, sucursal_id, fecha, total, distancia_km, estado) VALUES
(3, 3, NOW() - INTERVAL '3 hours', 1009.00, 4.12, 'PENDIENTE_FACTURA');

INSERT INTO detalle_pedido (pedido_id, producto_id, cantidad, precio, subtotal) VALUES
(3, 2, 1, 920.00, 920.00),
(3, 7, 1, 89.00, 89.00);