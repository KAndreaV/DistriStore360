import 'dart:convert';
import 'package:http/http.dart' as http;

class ApiService {
  // Única dirección permitida: IP Virtual de Keepalived -> NGINX Master/Backup
  static const String baseUrl = 'http://192.168.56.100';
  static String token = '';
  static String instanciaActiva = 'Sin verificar';

  static Map<String, String> get headers => {
        'Content-Type': 'application/json',
        if (token.isNotEmpty) 'Authorization': 'Bearer $token',
      };

  static Future login(String correo, String password) async {
    final res = await http
        .post(
          Uri.parse('$baseUrl/api/auth/login'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'correo': correo, 'password': password}),
        )
        .timeout(const Duration(seconds: 6));

    final data = jsonDecode(res.body);
    if (res.statusCode == 200) {
      token = data['token'];
      instanciaActiva = data['atendido_por'] ?? 'VIP .100';
      return {'ok': true, 'data': data};
    }
    return {'ok': false, 'error': data['error'] ?? 'Error HTTP ${res.statusCode}'};
  }

  static Future checkHealth() async {
    final res = await http
        .get(Uri.parse('$baseUrl/api/health'))
        .timeout(const Duration(seconds: 4));
    final data = jsonDecode(res.body);
    if (res.statusCode == 200) {
      instanciaActiva = '${data['instancia']} (vía VIP .100)';
      return {'ok': true, 'instancia': instanciaActiva};
    }
    return {'ok': false, 'error': 'HTTP ${res.statusCode}'};
  }

  static Future<List> getList(String endpoint) async {
    final res = await http.get(Uri.parse('$baseUrl$endpoint'), headers: headers);
    if (res.statusCode == 200) {
      final decoded = jsonDecode(res.body);
      if (decoded is List) return decoded;
      if (decoded is Map && decoded.containsKey('pedidos')) {
        instanciaActiva = decoded['atendido_por'] ?? instanciaActiva;
        return decoded['pedidos'];
      }
      if (decoded is Map && decoded.containsKey('historial')) {
        return decoded['historial'];
      }
    }
    throw Exception(jsonDecode(res.body)['error'] ?? 'Error HTTP ${res.statusCode}');
  }

  static Future<http.Response> post(String endpoint, Map body) {
    return http.post(
      Uri.parse('$baseUrl$endpoint'),
      headers: headers,
      body: jsonEncode(body),
    );
  }

  static Future<http.Response> put(String endpoint, Map body) {
    return http.put(
      Uri.parse('$baseUrl$endpoint'),
      headers: headers,
      body: jsonEncode(body),
    );
  }

  static Future<http.Response> delete(String endpoint) {
    return http.delete(Uri.parse('$baseUrl$endpoint'), headers: headers);
  }
}