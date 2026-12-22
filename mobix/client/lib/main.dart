// Mobix client: draws the app that Python describes and sends back what the user does.
//
//   mobix_client --server 127.0.0.1:PORT --assets /path/to/project/assets     (the preview window)
//   an APK built with `mobix build apk --native`                             (Python inside the app)
//   Mobix Preview on a phone, connected to `mobix runserver --phone`          (Python on the computer)
//   the web build in a browser window, where Windows blocks mobix_client.exe (mobix/render/browser.py)

import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'src/app.dart';
import 'src/browser.dart';
import 'src/os.dart';
import 'src/parse.dart';
import 'src/phone.dart';
import 'src/preview.dart';
import 'src/window.dart';

const _python = MethodChannel('mobix/python');

Future<void> main(List<String> args) async {
  WidgetsFlutterBinding.ensureInitialized();
  if (kIsWeb) {                        // served by Mobix itself: the page knows its server, a cookie is the code
    try {
      final conn = await connect('', tries: 20, remote: true);
      runApp(MobixClient(connection: conn, window: WindowSync(), onClosed: browserStopped));
    } catch (_) {
      browserStopped();
    }
    return;
  }
  var server = Platform.environment['MOBIX_SERVER'] ?? '127.0.0.1:8550';
  for (var i = 0; i < args.length - 1; i++) {
    if (args[i] == '--server') server = args[i + 1];
    if (args[i] == '--assets') assetsDir = args[i + 1];
  }
  final window = WindowSync();
  await window.init();
  if (isPhone) {
    final own = await _python.invokeMethod<String>('server');
    if (own == null) {
      runApp(const PreviewApp());     // Mobix Preview: ask which computer to connect to
      return;
    }
    _python.setMethodCallHandler(androidCall);
    server = own;                     // the app's own Python, started inside this app
  }
  if (Platform.environment['MOBIX_PREVIEW'] == '1') {     // Mobix Preview in a window, to work on it
    runApp(const PreviewApp());
    await window.show();
    return;
  }
  // The preview window gets its pairing code from `mobix runserver` in an environment variable.
  final conn = await connect(server, token: Endpoint.parse(server).token ?? Platform.environment['MOBIX_TOKEN']);
  runApp(MobixClient(connection: conn, window: window, onClosed: () => exit(0)));
}
