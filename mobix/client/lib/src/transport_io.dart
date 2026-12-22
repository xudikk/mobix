import 'dart:io';
import 'dart:typed_data';

class Transport {
  final Socket _socket;
  Transport._(this._socket);

  static Future<Transport> open(String host, int port, Duration timeout,
      {required void Function(Uint8List) onData, required void Function() onDone}) async {
    final s = await Socket.connect(host, port, timeout: timeout);
    s.setOption(SocketOption.tcpNoDelay, true);
    s.listen(onData, onDone: onDone, onError: (_) => onDone(), cancelOnError: true);
    return Transport._(s);
  }

  void add(Uint8List bytes) => _socket.add(bytes);
  void close() => _socket.destroy();
}
