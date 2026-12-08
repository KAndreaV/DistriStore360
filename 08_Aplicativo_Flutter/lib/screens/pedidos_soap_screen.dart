import 'dart:convert';
import 'package:flutter/material.dart';
import '../services/api_service.dart';

class PedidosSoapScreen extends StatefulWidget {
  const PedidosSoapScreen({super.key});

  @override
  State<PedidosSoapScreen> createState() => _PedidosSoapScreenState();
}

class _PedidosSoapScreenState extends State<PedidosSoapScreen> {
  List<dynamic> _pedidos = [];
  String? _errorBd;

  @override
  void initState() {
    super.initState();
    _cargarPedidos();
  }

  void _msg(String text, {bool error = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(text), backgroundColor: error ? Colors.red.shade700 : Colors.green.shade700),
    );
  }

  Future<void> _cargarPedidos() async {
    try {
      final list = await ApiService.getList('/api/pedidos');
      if (mounted) setState(() { _pedidos = list; _errorBd = null; });
    } catch (e) {
      if (mounted) setState(() => _errorBd = 'Base principal caída ($e). Use la pestaña MongoDB Atlas para lectura.');
    }
  }

  Future<void> _facturarSoap(int pedidoId) async {
    final res = await ApiService.post('/api/pedidos/$pedidoId/facturar', {});
    final d = jsonDecode(res.body);
    if (res.statusCode == 200) {
      _msg('Factura SOAP XML generada para Pedido #$pedidoId');
      _cargarPedidos();
    } else {
      _msg(d['error'] ?? 'Fallo en SOAP', error: true);
    }
  }

  Future<void> _despachar(int pedidoId) async {
    final res = await ApiService.post('/api/despachos', {
      'pedido_id': pedidoId,
      'direccion': 'Dirección entrega Pedido #$pedidoId',
      'latitud_destino': -1.2450,
      'longitud_destino': -78.6220,
    });
    final d = jsonDecode(res.body);
    if (res.statusCode == 201) {
      _msg('Despacho registrado (Estado: ${d['estado']}, Envío: \$${d['costo_envio']})');
      _cargarPedidos();
    } else {
      _msg(d['error'] ?? 'No se puede despachar sin facturar', error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_errorBd != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Text(_errorBd!, style: const TextStyle(color: Colors.red, fontSize: 16, fontWeight: FontWeight.bold)),
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: _cargarPedidos,
      child: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _pedidos.length,
        itemBuilder: (_, i) {
          final p = _pedidos[i];
          return Card(
            child: ListTile(
              title: Text('Pedido #${p['id']} - ${p['cliente']} | Total: \$${p['total']}'),
              subtitle: Text('Sucursal: ${p['sucursal']} (${p['distancia_km']} km) | Estado: ${p['estado']}'),
              trailing: Wrap(
                spacing: 8,
                children: [
                  FilledButton(
                    onPressed: p['estado'] == 'PENDIENTE_FACTURA' ? () => _facturarSoap(p['id']) : null,
                    child: const Text('Facturar SOAP'),
                  ),
                  OutlinedButton(
                    onPressed: p['estado'] == 'FACTURADO' ? () => _despachar(p['id']) : null,
                    child: const Text('Despachar'),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}