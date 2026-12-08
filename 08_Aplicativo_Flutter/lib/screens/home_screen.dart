import 'package:flutter/material.dart';
import '../services/api_service.dart';
import 'mapa_pedido_screen.dart';
import 'pedidos_soap_screen.dart';
import 'crud_productos_screen.dart';
import 'mongodb_historial_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;

  Future<void> _verificarBalanceo() async {
    try {
      final res = await ApiService.checkHealth();
      if (!mounted) return;
      setState(() {});
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(res['ok'] == true ? 'Balanceador OK -> ${res['instancia']}' : 'Error: ${res['error']}'),
          backgroundColor: res['ok'] == true ? Colors.green.shade700 : Colors.red.shade700,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Fallo de red con VIP .100: $e'), backgroundColor: Colors.red.shade700),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        title: Row(
          children: [
            const Text('DistriStore 360', style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(width: 12),
            Chip(label: Text('VIP: 192.168.56.100 | ${ApiService.instanciaActiva}', style: const TextStyle(fontSize: 12))),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Probar Balanceo NGINX / Keepalived',
            icon: const Icon(Icons.network_check),
            onPressed: _verificarBalanceo,
          ),
        ],
      ),
      body: IndexedStack(
        index: _tab,
        children: [
          MapaPedidoScreen(onPedidoCreado: () => setState(() {})),
          const PedidosSoapScreen(),
          const CrudProductosScreen(),
          const MongoDbHistorialScreen(),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.map), label: 'Mapa y Pedido'),
          NavigationDestination(icon: Icon(Icons.receipt_long), label: 'Pedidos / SOAP'),
          NavigationDestination(icon: Icon(Icons.inventory_2), label: 'CRUD Productos'),
          NavigationDestination(icon: Icon(Icons.storage), label: 'MongoDB Atlas'),
        ],
      ),
    );
  }
}