// Mobix Preview: shows apps running on a computer over Wi-Fi (`mobix runserver --phone`) or the USB
// cable (`--usb`). It opens from the QR code, connects by itself, comes back by itself when the
// computer's server restarts, and says in words what is wrong when it can't connect.

import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'app.dart';
import 'phone.dart';
import 'window.dart';

const _python = MethodChannel('mobix/python');

Future<T?> _native<T>(String method, [dynamic arguments]) async {
  try {
    return await _python.invokeMethod<T>(method, arguments);
  } catch (_) {
    return null;
  }
}

/// An address inside a home or office network (or the cable): nothing on the internet.
bool isPrivate(String host) {
  final p = host.split('.').map(int.tryParse).toList();
  if (p.length != 4 || p.any((n) => n == null || n < 0 || n > 255)) return host == 'localhost';
  final a = p[0]!, b = p[1]!;
  return a == 10 || a == 127 || (a == 192 && b == 168) || (a == 172 && b >= 16 && b < 32);
}

String _network(String ip) => ip.contains('.') ? ip.substring(0, ip.lastIndexOf('.')) : ip;

/// Why the computer can't be reached, in words. [mine]: this phone's own addresses.
String explain(Object error, Endpoint at, List<String> mine) {
  if (at.host.startsWith('127.')) {
    return 'The cable is not forwarding yet. Keep the phone plugged in and run `mobix runserver --usb` on the computer.';
  }
  final code = error is SocketException ? error.osError?.errorCode : null;
  final text = error.toString().toLowerCase();
  if (code == 111 || code == 61 || code == 10061 || text.contains('refused')) {
    return 'The computer ${at.host} answers, but no Mobix app runs on port ${at.port}. '
        'Start `mobix runserver --phone` there and scan its QR code again.';
  }
  if (mine.isEmpty) return 'This phone is not on Wi-Fi. Connect it to the same Wi-Fi as the computer.';
  if (isPrivate(at.host) && !mine.any((ip) => _network(ip) == _network(at.host))) {
    return 'The phone (${mine.first}) and the computer (${at.host}) look like they are on different networks. '
        'Connect both to the same Wi-Fi, and turn off mobile data and VPN on the phone.';
  }
  return 'No answer from ${at.host}. Most often the firewall of the computer stops it: run '
      '`mobix runserver --phone` again and answer y when it asks to open the port. '
      'Without Wi-Fi it works on the USB cable: `mobix runserver --usb`.';
}

/// Why the computer closed the connection ([refused] is its ['x', reason, ...] message).
String? explainRefusal(List? refused) => switch (refused?.elementAtOrNull(1)) {
      'code' => 'The code after the / is not the one of this app. Scan the QR code in the terminal again.',
      'version' => 'This Mobix Preview does not fit Mobix ${refused!.elementAtOrNull(2) ?? ''} on the computer. '
          'Install the Mobix Preview of that version (the page of the QR code has it).',
      null => null,
      _ => 'The computer refused the connection.',
    };

class PreviewApp extends StatefulWidget {
  const PreviewApp({super.key});

  @override
  State<PreviewApp> createState() => _PreviewAppState();
}

class _PreviewAppState extends State<PreviewApp> with WidgetsBindingObserver {
  final _field = TextEditingController();
  Connection? _conn;
  String? _error;
  String? _device;
  bool _busy = false;
  String? _again;        // the address to come back to after the connection was lost
  int _attempt = 0;      // a newer connect or a cancel makes older ones stop

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    // A QR code scanned while the app is already open.
    _python.setMethodCallHandler((call) async {
      if (call.method == 'link' && call.arguments is String) _open(call.arguments as String);
      await androidCall(call);
    });
    _start();
  }

  Future<void> _start() async {
    _device = await _native<String>('device');
    final link = await _native<String>('linkAddress') ?? Platform.environment['MOBIX_PREVIEW_ADDRESS'];
    if (link != null) return _open(link);
    final last = await _native<String>('lastAddress');
    if (last != null && mounted) setState(() => _field.text = last);
  }

  /// From a link: an address of the own network connects at once, any other waits for a tap.
  void _open(String address) {
    if (!mounted) return;
    setState(() => _field.text = address);
    if (isPrivate(Endpoint.parse(address).host)) _go();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Android may cut the connection while the phone is locked: come back at once when it is looked at again.
    if (state == AppLifecycleState.resumed && _again != null && !_busy) _reconnect(_again!);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _field.dispose();
    super.dispose();
  }

  Future<List<String>> _mine() async {
    try {
      final all = await NetworkInterface.list(type: InternetAddressType.IPv4);
      return [for (final i in all) for (final a in i.addresses) if (!a.isLoopback && !a.isLinkLocal) a.address];
    } catch (_) {
      return const [];
    }
  }

  Future<void> _go() async {
    if (_field.text.trim().isEmpty) {
      setState(() => _error = 'Scan the QR code of `mobix runserver --phone` with the camera, or type its address.');
      return;
    }
    final at = Endpoint.parse(_field.text);
    final attempt = ++_attempt;
    _conn?.close();
    setState(() {
      _conn = null;
      _again = null;
      _busy = true;
      _error = null;
    });
    try {
      final conn = await connect('$at', tries: 1, remote: true, device: _device, timeout: const Duration(seconds: 4));
      if (attempt != _attempt || !mounted) return conn.close();
      _show(conn, '$at');
    } catch (e) {
      final why = explain(e, at, await _mine());
      if (attempt == _attempt && mounted) setState(() => _error = why);
    } finally {
      if (attempt == _attempt && mounted) setState(() => _busy = false);
    }
  }

  void _show(Connection conn, String address) {
    unawaited(_native<void>('saveAddress', address));
    setState(() {
      _conn = conn;
      _again = address;
      _busy = false;
      _error = null;
    });
  }

  /// The computer went away (runserver stopped, Wi-Fi dropped): keep trying until it is back.
  Future<void> _reconnect(String address) async {
    final attempt = ++_attempt;
    setState(() => _busy = true);
    while (mounted && attempt == _attempt) {
      try {
        final conn = await connect(address, tries: 0, remote: true, device: _device, timeout: const Duration(seconds: 3));
        if (attempt != _attempt || !mounted) return conn.close();
        return _show(conn, address);
      } catch (_) {
        await Future.delayed(const Duration(milliseconds: 1200));
      }
    }
  }

  void _lost(Connection conn) {
    if (!mounted || !identical(conn, _conn)) return;
    final why = explainRefusal(conn.refused);
    final address = _again;
    setState(() {
      _conn = null;
      if (why != null || conn.received == 0) {
        _again = null;
        _error = why ?? 'The computer refused the connection. Scan the QR code in the terminal again.';
      }
    });
    if (_again != null && address != null) _reconnect(address);
  }

  void _cancel() {
    _attempt++;
    setState(() {
      _again = null;
      _busy = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final conn = _conn;
    if (conn != null) {
      return MobixClient(key: ValueKey(conn), connection: conn, window: WindowSync(), onClosed: () => _lost(conn));
    }
    final waiting = _busy && _again != null;
    ThemeData theme(Brightness b) => ThemeData(colorSchemeSeed: const Color(0xFF4F46E5), brightness: b, useMaterial3: true);
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: theme(Brightness.light),
      darkTheme: theme(Brightness.dark),
      home: Builder(
        builder: (context) => Scaffold(
          body: SafeArea(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, spacing: 16, children: [
                const SizedBox(height: 24),
                const Text('Mobix Preview', style: TextStyle(fontSize: 30, fontWeight: FontWeight.w800)),
                if (waiting) ...[
                  Text('The app on $_again stopped. It opens again here by itself when `mobix runserver` is back.'),
                  const LinearProgressIndicator(),
                  OutlinedButton(onPressed: _cancel, child: const Text('Another address')),
                ] else ...[
                  const Text('Run `mobix runserver --phone` on your computer and scan its QR code with the camera, '
                      'or type the address it shows.'),
                  TextField(
                    controller: _field,
                    keyboardType: TextInputType.url,
                    autocorrect: false,
                    enableSuggestions: false,
                    decoration: const InputDecoration(
                        labelText: 'Address', hintText: '192.168.1.20:8550/k3m9qxa2fd', border: OutlineInputBorder()),
                    onSubmitted: (_) => _go(),
                  ),
                  FilledButton(onPressed: _busy ? null : _go, child: Text(_busy ? 'Connecting…' : 'Connect')),
                  if (_error != null)
                    Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error, fontSize: 15)),
                ],
              ]),
            ),
          ),
        ),
      ),
    );
  }
}
