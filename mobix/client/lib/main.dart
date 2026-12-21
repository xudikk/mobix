// Mobix client: draws the app that Python describes and sends back what the user does.
//
//   mobix_client --server 127.0.0.1:PORT --assets /path/to/project/assets     (the preview window)
//   an APK built with `mobix build apk --native`                             (Python inside the app)
//   Mobix Preview on a phone, connected to `mobix runserver --phone`          (Python on the computer)

import 'dart:io';
import 'dart:ui';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'src/app.dart';
import 'src/parse.dart';
import 'src/window.dart';

const protocol = 1;
const _python = MethodChannel('mobix/python');

Future<Connection> connect(String server, {int tries = 400, bool remote = false, String? token}) async {
  final at = Endpoint.parse(server);
  token ??= at.token;
  final conn = Connection(at.host, at.port)..remote = remote;
  // Python may still be starting: keep trying for a while.
  for (var attempt = 0;; attempt++) {
    try {
      await conn.open();
      break;
    } catch (e) {
      if (attempt >= tries) rethrow;
      await Future.delayed(Duration(milliseconds: attempt < 100 ? 20 : 100));
    }
  }
  final view = PlatformDispatcher.instance.views.first;
  final b = PlatformDispatcher.instance.platformBrightness;
  conn.send([
    'hello',
    {
      'protocol': protocol,
      'platform': Platform.operatingSystem,
      'brightness': b == Brightness.dark ? 'dark' : 'light',
      'width': view.physicalSize.width / view.devicePixelRatio,
      'height': view.physicalSize.height / view.devicePixelRatio,
      'web': false,
      'remote': remote,
      'token': ?token,
    }
  ]);
  return conn;
}

Future<void> main(List<String> args) async {
  WidgetsFlutterBinding.ensureInitialized();
  var server = Platform.environment['MOBIX_SERVER'] ?? '127.0.0.1:8550';
  for (var i = 0; i < args.length - 1; i++) {
    if (args[i] == '--server') server = args[i + 1];
    if (args[i] == '--assets') assetsDir = args[i + 1];
  }
  final window = WindowSync();
  await window.init();
  if (Platform.isAndroid || Platform.isIOS) {
    final own = await _python.invokeMethod<String>('server');
    if (own == null) {
      runApp(const PreviewApp());     // Mobix Preview: ask which computer to connect to
      return;
    }
    server = own;                     // the app's own Python, started inside this app
  }
  // The preview window gets its pairing code from `mobix runserver` in an environment variable.
  final conn = await connect(server, token: Endpoint.parse(server).token ?? Platform.environment['MOBIX_TOKEN']);
  runApp(MobixClient(connection: conn, window: window, onClosed: () => exit(0)));
}

/// Mobix Preview: shows apps running on a computer (`mobix runserver --phone`) over Wi-Fi.
class PreviewApp extends StatefulWidget {
  const PreviewApp({super.key});

  @override
  State<PreviewApp> createState() => _PreviewAppState();
}

class _PreviewAppState extends State<PreviewApp> {
  final _field = TextEditingController();
  Connection? _conn;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    // A scanned QR code (mobix://IP:PORT) fills in the address; the user still taps Connect.
    _python.invokeMethod<String>('linkAddress').then((link) async {
      final v = link ?? await _python.invokeMethod<String>('lastAddress');
      if (v != null && mounted) setState(() => _field.text = v);
    });
  }

  Future<void> _go() async {
    final address = Endpoint.parse(_field.text).toString();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final conn = await connect(address, tries: 30, remote: true);
      await _python.invokeMethod('saveAddress', address);
      setState(() => _conn = conn);
    } catch (e) {
      setState(() => _error = "Can't reach $address. Is `mobix runserver --phone` running on the same Wi-Fi?");
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final conn = _conn;
    if (conn != null) {
      return MobixClient(
        key: ValueKey(conn),
        connection: conn,
        window: WindowSync(),
        onClosed: () => setState(() {
          _conn = null;
          // Nothing ever came: the computer closed the connection at once (a wrong pairing code).
          _error = conn.received == 0
              ? 'The computer refused the connection. Check the code after the / '
                  '(it is new every time `mobix runserver --phone` starts).'
              : 'The computer stopped the app. Connect again when it runs.';
        }),
      );
    }
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorSchemeSeed: const Color(0xFF4F46E5), useMaterial3: true),
      home: Scaffold(
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: [
              const SizedBox(height: 24),
              const Text('Mobix Preview', style: TextStyle(fontSize: 30, fontWeight: FontWeight.w800)),
              const Text('Run `mobix runserver --phone` on your computer and scan its QR code, or type the address '
                  'it shows (with the code after the /).'),
              TextField(
                controller: _field,
                keyboardType: TextInputType.url,
                decoration: const InputDecoration(labelText: 'Address', hintText: '192.168.1.20:8550/k3m9qxa2fd'),
                onSubmitted: (_) => _go(),
              ),
              FilledButton(onPressed: _busy ? null : _go, child: Text(_busy ? 'Connecting…' : 'Connect')),
              if (_error != null) Text(_error!, style: const TextStyle(color: Color(0xFFDC2626))),
            ]),
          ),
        ),
      ),
    );
  }
}
