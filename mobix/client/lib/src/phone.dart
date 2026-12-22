// The phone's camera, files, location and notifications for Python: one request, one answer.

import 'dart:io';

import 'package:flutter/services.dart';

import 'os.dart';

const _phone = MethodChannel('mobix/phone');
const _chunk = 1024 * 1024;

/// A notification was tapped while the app is open: the shown app takes its route.
void Function(String route)? openRoute;

/// Calls from Android on the "mobix/python" channel that concern the running app.
Future<dynamic> androidCall(MethodCall call) async {
  if (call.method == 'route' && call.arguments is String) openRoute?.call(call.arguments as String);
}

/// Python asked ["c", 1, "phone", {call, method, args}]. The answer is a page event "phone_result":
/// {call, value} or {call, error: code, message}. In Mobix Preview over Wi-Fi the files that were picked
/// are on the phone while Python runs on the computer: their bytes go first, as ["f", call, index, bytes].
Future<void> phoneRequest(Map<String, dynamic> msg, {required bool remote, required void Function(dynamic) send}) async {
  final call = msg['call'];
  void answer(Map<String, dynamic> data) => send(['e', 1, 'phone_result', {'call': call, ...data}]);
  try {
    if (!isAndroid) {
      answer({'error': 'unsupported', 'message': 'Only on a phone'});
      return;
    }
    var value = await _phone.invokeMethod<dynamic>(msg['method'] as String, msg['args'] ?? const <String, dynamic>{});
    if (remote && value is List) value = await sendFiles(call, value, send);
    answer({'value': value});
  } on PlatformException catch (e) {
    answer({'error': e.code, 'message': e.message});
  } on MissingPluginException {
    answer({'error': 'unsupported', 'message': 'This Mobix Preview is too old'});
  } catch (e) {
    answer({'error': 'failed', 'message': e.toString()});
  }
}

Future<List> sendFiles(dynamic call, List files, void Function(dynamic) send) async {
  final out = [];
  for (final (i, f) in files.indexed) {
    if (f is! Map || f['path'] is! String) return files;
    final file = File(f['path'] as String);
    final open = await file.open();
    try {
      while (true) {
        final part = await open.read(_chunk);
        if (part.isEmpty) break;
        send(['f', call, i, part]);
        await Future<void>.delayed(Duration.zero);    // the screen keeps moving meanwhile
      }
    } finally {
      await open.close();
    }
    try {
      await file.parent.delete(recursive: true);      // the copy in the phone's cache is done with
    } catch (_) {}
    out.add({...f, 'path': null});
  }
  return out;
}
