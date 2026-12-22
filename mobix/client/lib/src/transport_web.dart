import 'dart:async';
import 'dart:js_interop';
import 'dart:typed_data';

@JS('WebSocket')
extension type _WebSocket._(JSObject _) implements JSObject {
  external factory _WebSocket(String url);
  external set binaryType(String v);
  external set onopen(JSFunction f);
  external set onclose(JSFunction f);
  external set onmessage(JSFunction f);
  external void send(JSAny data);
  external void close();
}

extension type _Message._(JSObject _) implements JSObject {
  external JSAny? get data;
}

class Transport {
  final _WebSocket _socket;
  Transport._(this._socket);

  /// Always to the server this page came from: [host] and [port] are for the socket version.
  static Future<Transport> open(String host, int port, Duration timeout,
      {required void Function(Uint8List) onData, required void Function() onDone}) async {
    final page = Uri.base;
    final socket = _WebSocket(page.replace(scheme: page.scheme == 'https' ? 'wss' : 'ws', path: '${page.path}ws',
        query: null, fragment: null).removeFragment().toString());
    final opened = Completer<void>();
    socket
      ..binaryType = 'arraybuffer'
      ..onopen = (() {
        if (!opened.isCompleted) opened.complete();
      }).toJS
      ..onmessage = ((_Message m) {
        final d = m.data;
        if (d.isA<JSArrayBuffer>()) onData((d as JSArrayBuffer).toDart.asUint8List());
      }).toJS
      ..onclose = ((JSAny? _) {
        opened.isCompleted ? onDone() : opened.completeError(StateError('No connection to Mobix'));
      }).toJS;
    try {
      await opened.future.timeout(timeout);
    } catch (_) {
      socket.close();
      rethrow;
    }
    return Transport._(socket);
  }

  void add(Uint8List bytes) => _socket.send(bytes.toJS);
  void close() => _socket.close();
}
