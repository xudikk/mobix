// Mobix client: draws the app that Python describes and sends back what the user does.
//
//   mobix_client --server 127.0.0.1:PORT --assets /path/to/project/assets

import 'dart:io';
import 'dart:ui';

import 'package:material_ui/material_ui.dart';

import 'src/app.dart';
import 'src/parse.dart';
import 'src/window.dart';

const protocol = 1;

Future<void> main(List<String> args) async {
  WidgetsFlutterBinding.ensureInitialized();
  var server = Platform.environment['MOBIX_SERVER'] ?? '127.0.0.1:8550';
  for (var i = 0; i < args.length - 1; i++) {
    if (args[i] == '--server') server = args[i + 1];
    if (args[i] == '--assets') assetsDir = args[i + 1];
  }
  final window = WindowSync();
  await window.init();
  final parts = server.split(':');
  final conn = Connection(parts[0], int.parse(parts[1]));
  await conn.open();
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
    }
  ]);
  runApp(MobixClient(connection: conn, window: window));
}
