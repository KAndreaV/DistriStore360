import 'package:flutter/material.dart';
import '../services/api_service.dart';

class MongoDbHistorialScreen extends StatefulWidget {
  const MongoDbHistorialScreen({super.key});

  @override
  State<MongoDbHistorialScreen> createState() => _MongoDbHistorialScreenState();
}

class _MongoDbHistorialScreenState extends State<MongoDbHistorialScreen> {
  List<dynamic> _historial = [];

  @override
  void initState() {
    super.initState();
    _cargar();
  }

  Future<void> _cargar() async {
    try {
      final list = await ApiService.getList('/api/historial-replicado');
      if (mounted) setState(() => _historial = list);
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(12),
          color: Colors.grey.shade100,
          child: const Text(
            'Historial Replicado en MongoDB Atlas (Apache Kafka) — Modo Solo Lectura',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
        ),
        Expanded(
          child: ListView.builder(
            padding: const EdgeInsets.all(16),
            itemCount: _historial.length,
            itemBuilder: (_, i) {
              final h = _historial[i];
              return Card(
                child: ListTile(
                  leading: const Icon(Icons.cloud_done),
                  title: Text('Pedido #${h['pedido_id']} | Total: \$${h['total']}'),
                  subtitle: Text('Sucursal: ${h['sucursal_nombre']} (${h['distancia_km']} km) | Origen: ${h['instancia_origen']}'),
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}