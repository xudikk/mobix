import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:mobix_client/src/app.dart';
import 'package:mobix_client/src/preview.dart';
import 'package:mobix_client/src/wire.dart';

void main() {
  test('the address in every form a person or a QR code gives it', () {
    for (final t in ['192.168.1.20:8550/k3m9', ' http://192.168.1.20:8550/k3m9/ ', 'mobix://192.168.1.20/k3m9']) {
      expect(Endpoint.parse(t).toString(), '192.168.1.20:8550/k3m9');
    }
  });

  test('a failed connection says what to do', () {
    final at = Endpoint.parse('192.168.1.20:8550/k3m9');
    final timeout = SocketException('Connection timed out');
    expect(explain(const SocketException('x', osError: OSError('Connection refused', 111)), at, ['192.168.1.5']),
        contains('no Mobix app runs on port 8550'));
    expect(explain(timeout, at, []), contains('not on Wi-Fi'));
    expect(explain(timeout, at, ['192.168.0.7']), contains('different networks'));
    expect(explain(timeout, at, ['192.168.1.5']), contains('firewall'));
    expect(explain(timeout, Endpoint.parse('127.0.0.1:8550/x'), []), contains('--usb'));
    expect(explainRefusal(['x', 'code']), contains('Scan the QR code'));
    expect(explainRefusal(['x', 'version', '0.8.0']), contains('0.8.0'));
    expect(explainRefusal(null), isNull);
  });

  test('links connect by themselves only inside the own network', () {
    expect(['10.0.0.2', '192.168.1.1', '172.20.1.1', '127.0.0.1'].every(isPrivate), isTrue);
    expect(['8.8.8.8', '172.32.0.1', 'example.com', '192.168.1'].any(isPrivate), isFalse);
  });

  test('a first screen that comes before the widgets is not lost', () async {
    final server = await ServerSocket.bind('127.0.0.1', 0);
    server.listen((s) => s
      ..add(frame(['p', 1]))
      ..add(frame(['p', 2])));
    final conn = Connection('127.0.0.1', server.port);
    await conn.open();
    while (conn.received < 2) {
      await Future.delayed(const Duration(milliseconds: 5));
    }
    final got = [];
    conn.onMessage = got.add;
    expect(got, [
      ['p', 1],
      ['p', 2]
    ]);
    conn.close();
    await server.close();
  });

  test('a refusal is kept for the message on the phone', () async {
    final server = await ServerSocket.bind('127.0.0.1', 0);
    server.listen((s) async {
      s.add(Uint8List.fromList(frame(['x', 'code'])));
      await s.flush();
      await s.close();
    });
    final conn = Connection('127.0.0.1', server.port);
    await conn.open();
    while (!conn.closed) {
      await Future.delayed(const Duration(milliseconds: 5));
    }
    expect(conn.refused, ['x', 'code']);
    await server.close();
  });
}
