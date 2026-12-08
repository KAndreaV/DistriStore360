import 'dart:convert';
import 'package:flutter/material.dart';
import '../services/api_service.dart';

class CrudProductosScreen extends StatefulWidget {
  const CrudProductosScreen({super.key});

  @override
  State<CrudProductosScreen> createState() => _CrudProductosScreenState();
}

class _CrudProductosScreenState extends State<CrudProductosScreen> {
  List<dynamic> _productos = [];

  @override
  void initState() {
    super.initState();
    _cargar();
  }

  void _msg(String text, {bool error = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(text), backgroundColor: error ? Colors.red.shade700 : Colors.green.shade700),
    );
  }

  Future<void> _cargar() async {
    try {
      final list = await ApiService.getList('/api/productos');
      if (mounted) setState(() => _productos = list);
    } catch (e) {
      _msg('$e', error: true);
    }
  }

  Future<void> _dialogoProducto({Map<String, dynamic>? prod}) async {
    final nomCtrl = TextEditingController(text: prod?['nombre'] ?? '');
    final preCtrl = TextEditingController(text: prod?['precio']?.toString() ?? '50.00');
    int catId = prod?['categoria_id'] ?? 1;

    await showDialog(
      context: context,
      builder: (_) => AlertDialog(
        title: Text(prod == null ? 'Registrar Producto' : 'Actualizar Producto #${prod['id']}'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: nomCtrl, decoration: const InputDecoration(labelText: 'Nombre')),
            const SizedBox(height: 10),
            TextField(controller: preCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Precio')),
            const SizedBox(height: 10),
            DropdownButtonFormField<int>(
              value: catId,
              items: const [
                DropdownMenuItem(value: 1, child: Text('1 - Computación y Laptops')),
                DropdownMenuItem(value: 2, child: Text('2 - Periféricos y Accesorios')),
                DropdownMenuItem(value: 3, child: Text('3 - Redes y Conectividad')),
              ],
              onChanged: (v) => catId = v ?? 1,
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancelar')),
          FilledButton(
            onPressed: () async {
              final body = {
                'nombre': nomCtrl.text.trim(),
                'precio': double.tryParse(preCtrl.text) ?? 0,
                'categoria_id': catId,
              };
              final res = prod == null
                  ? await ApiService.post('/api/productos', body)
                  : await ApiService.put('/api/productos/${prod['id']}', body);
              final d = jsonDecode(res.body);
              if (mounted) Navigator.pop(context);
              if (res.statusCode == 200 || res.statusCode == 201) {
                _msg('Operación exitosa');
                _cargar();
              } else {
                // Aquí mostrará el mensaje si otro usuario eliminó el producto antes de actualizar
                _msg(d['error'] ?? 'Error al guardar', error: true);
              }
            },
            child: const Text('Guardar'),
          ),
        ],
      ),
    );
  }

  Future<void> _desactivar(int id) async {
    final res = await ApiService.delete('/api/productos/$id');
    final d = jsonDecode(res.body);
    if (res.statusCode == 200) {
      _msg(d['mensaje']);
      _cargar();
    } else {
      _msg(d['error'] ?? 'Error al desactivar', error: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _dialogoProducto(),
        icon: const Icon(Icons.add),
        label: const Text('Nuevo Producto'),
      ),
      body: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _productos.length,
        itemBuilder: (_, i) {
          final pr = _productos[i];
          final activo = pr['estado'] == true;
          return Card(
            child: ListTile(
              title: Text('${pr['nombre']} (\$${pr['precio']})'),
              subtitle: Text('Categoría: ${pr['categoria_nombre']} | Estado: ${activo ? "ACTIVO" : "ELIMINADO (NO DISPONIBLE)"}'),
              trailing: Wrap(
                spacing: 8,
                children: [
                  IconButton(
                    tooltip: 'Editar (si fue eliminado, el servidor rechazará con 409)',
                    icon: const Icon(Icons.edit),
                    onPressed: () => _dialogoProducto(prod: pr),
                  ),
                  IconButton(
                    tooltip: 'Eliminación lógica',
                    icon: const Icon(Icons.delete_outline, color: Colors.red),
                    onPressed: activo ? () => _desactivar(pr['id']) : null,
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