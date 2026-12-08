import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';
import '../services/api_service.dart';

class MapaPedidoScreen extends StatefulWidget {
  final VoidCallback onPedidoCreado;
  const MapaPedidoScreen({super.key, required this.onPedidoCreado});

  @override
  State<MapaPedidoScreen> createState() => _MapaPedidoScreenState();
}

class _MapaPedidoScreenState extends State<MapaPedidoScreen> {
  List<dynamic> _sucursales = [];
  List<dynamic> _productos = [];
  List<dynamic> _clientes = [];

  LatLng _destino = const LatLng(-1.2450, -78.6220);
  int _clienteId = 1;
  int _productoId = 12; // Producto 12 tiene stock=1 en Ambato para probar concurrencia
  int _cantidad = 1;

  @override
  void initState() {
    super.initState();
    _cargarCatalogos();
  }

  void _msg(String text, {bool error = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(text), backgroundColor: error ? Colors.red.shade700 : Colors.green.shade700),
    );
  }

  Future<void> _cargarCatalogos() async {
    try {
      final s = await ApiService.getList('/api/sucursales');
      final p = await ApiService.getList('/api/productos?activos=true');
      final c = await ApiService.getList('/api/clientes');
      if (mounted) {
        setState(() {
          _sucursales = s;
          _productos = p;
          _clientes = c;
          if (_productos.isNotEmpty && !_productos.any((x) => x['id'] == _productoId)) {
            _productoId = _productos.first['id'];
          }
        });
      }
    } catch (e) {
      _msg('Error cargando catálogos: $e', error: true);
    }
  }

  Future<void> _verInventarioSucursal(int sid, String nombre) async {
    try {
      final inv = await ApiService.getList('/api/sucursales/$sid/inventario');
      if (!mounted) return;
      showDialog(
        context: context,
        builder: (_) => AlertDialog(
          title: Text('Inventario: $nombre'),
          content: SizedBox(
            width: 360,
            height: 280,
            child: ListView.builder(
              itemCount: inv.length,
              itemBuilder: (_, i) => ListTile(
                dense: true,
                title: Text(inv[i]['producto']),
                trailing: Text(
                  'Stock: ${inv[i]['stock']}',
                  style: TextStyle(fontWeight: FontWeight.bold, color: inv[i]['stock'] > 0 ? Colors.black : Colors.red),
                ),
              ),
            ),
          ),
          actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cerrar'))],
        ),
      );
    } catch (e) {
      _msg('$e', error: true);
    }
  }

  Future<http.Response> _enviarPedido() {
    return ApiService.post('/api/pedidos', {
      'cliente_id': _clienteId,
      'latitud_destino': _destino.latitude,
      'longitud_destino': _destino.longitude,
      'direccion': 'Destino (${_destino.latitude.toStringAsFixed(4)}, ${_destino.longitude.toStringAsFixed(4)})',
      'items': [
        {'producto_id': _productoId, 'cantidad': _cantidad}
      ]
    });
  }

  Future<void> _confirmarPedido() async {
    final res = await _enviarPedido();
    final d = jsonDecode(res.body);
    if (res.statusCode == 201) {
      ApiService.instanciaActiva = d['atendido_por'] ?? ApiService.instanciaActiva;
      _msg('Pedido #${d['pedido_id']} -> ${d['sucursal_asignada']} (${d['distancia_km']} km) | Kafka: ${d['kafka_publicado']}');
      widget.onPedidoCreado();
    } else {
      _msg(d['error'] ?? 'Error al registrar pedido', error: true);
    }
  }

  Future<void> _probarConcurrencia() async {
    final res = await Future.wait([_enviarPedido(), _enviarPedido()]);
    final r1 = jsonDecode(res[0].body);
    final r2 = jsonDecode(res[1].body);
    _msg('Concurrencia -> Req1(${res[0].statusCode}): ${r1['mensaje'] ?? r1['error']} | Req2(${res[1].statusCode}): ${r2['mensaje'] ?? r2['error']}');
    widget.onPedidoCreado();
  }

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          flex: 3,
          child: FlutterMap(
            options: MapOptions(
              initialCenter: const LatLng(-1.2416, -78.6197),
              initialZoom: 7.5,
              onTap: (_, point) => setState(() => _destino = point),
            ),
            children: [
              TileLayer(urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', userAgentPackageName: 'ec.uta.distristore360'),
              MarkerLayer(
                markers: [
                  ..._sucursales.map((s) => Marker(
                        point: LatLng((s['latitud'] as num).toDouble(), (s['longitud'] as num).toDouble()),
                        width: 130,
                        height: 60,
                        child: GestureDetector(
                          onTap: () => _verInventarioSucursal(s['id'], s['nombre']),
                          child: Column(
                            children: [
                              const Icon(Icons.store, color: Colors.blue, size: 30),
                              Container(
                                color: Colors.white,
                                padding: const EdgeInsets.symmetric(horizontal: 4),
                                child: Text(s['ciudad'], style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
                              ),
                            ],
                          ),
                        ),
                      )),
                  Marker(
                    point: _destino,
                    width: 100,
                    height: 60,
                    child: const Column(
                      children: [
                        Icon(Icons.location_on, color: Colors.red, size: 34),
                        Text('Destino', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, backgroundColor: Colors.white)),
                      ],
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        Expanded(
          flex: 2,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('Pedido y Concurrencia', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                const SizedBox(height: 6),
                Text('Destino: ${_destino.latitude.toStringAsFixed(4)}, ${_destino.longitude.toStringAsFixed(4)} (Clic en mapa)'),
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  value: _clientes.any((c) => c['id'] == _clienteId) ? _clienteId : null,
                  decoration: const InputDecoration(labelText: 'Cliente'),
                  items: _clientes.map<DropdownMenuItem<int>>((c) => DropdownMenuItem(value: c['id'], child: Text(c['nombres']))).toList(),
                  onChanged: (v) => setState(() => _clienteId = v ?? 1),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  value: _productos.any((p) => p['id'] == _productoId) ? _productoId : null,
                  decoration: const InputDecoration(labelText: 'Producto (Activos)'),
                  items: _productos
                      .map<DropdownMenuItem<int>>((p) => DropdownMenuItem(value: p['id'], child: Text('${p['nombre']} (\$${p['precio']})')))
                      .toList(),
                  onChanged: (v) => setState(() => _productoId = v ?? 1),
                ),
                const SizedBox(height: 12),
                TextFormField(
                  initialValue: '1',
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Cantidad'),
                  onChanged: (v) => _cantidad = int.tryParse(v) ?? 1,
                ),
                const SizedBox(height: 16),
                FilledButton.icon(
                  onPressed: _confirmarPedido,
                  icon: const Icon(Icons.shopping_cart_checkout),
                  label: const Text('Confirmar Pedido'),
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: _probarConcurrencia,
                  icon: const Icon(Icons.bolt),
                  label: const Text('Probar Concurrencia (2 simultáneos)'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}