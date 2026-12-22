import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:mobix_client/src/app.dart';
import 'package:mobix_client/src/wire.dart';

void main() {
  test('frames survive any chunking, one byte at a time included', () {
    final msgs = [
      ['p', [], [], []],
      {'text': 'Salom 👋' * 50, 'n': -3, 'big': 1 << 40, 'f': 1.5, 'ref': const Ref(9)},
      List.generate(300, (i) => i),
    ];
    final stream = BytesBuilder();
    for (final m in msgs) {
      stream.add(frame(m));
    }
    final bytes = stream.toBytes();
    for (final size in [1, 2, 3, 7, 64, 1000, bytes.length]) {
      final reader = FrameReader();
      final got = [];
      for (var i = 0; i < bytes.length; i += size) {
        final end = i + size < bytes.length ? i + size : bytes.length;
        reader.add(Uint8List.sublistView(bytes, i, end), (b) => got.add(decode(b)));
      }
      expect(got.length, msgs.length, reason: 'chunk size $size');
      expect(got[0], msgs[0]);
      expect((got[1] as Map)['text'], (msgs[1] as Map)['text']);
      expect((got[1] as Map)['ref'], const Ref(9));
      expect(got[2], msgs[2]);
      expect(reader.buffered, 0);
    }
  });

  test('bytes travel as bytes, not as a list of numbers', () {
    final data = Uint8List.fromList(List.generate(70000, (i) => i % 256));
    final body = frame(['f', 1, 0, data]);
    expect(body.length, lessThan(70020));
    expect((decode(Uint8List.sublistView(body, 4)) as List)[3], data);
  });

  test('addresses with and without the pairing code', () {
    var e = Endpoint.parse('192.168.1.20:8550/k3m9qxa2fd');
    expect([e.host, e.port, e.token], ['192.168.1.20', 8550, 'k3m9qxa2fd']);
    e = Endpoint.parse(' mobix://10.0.0.5:9000/abc/ ');
    expect([e.host, e.port, e.token], ['10.0.0.5', 9000, 'abc']);
    e = Endpoint.parse('10.0.0.5');
    expect([e.host, e.port, e.token], ['10.0.0.5', 8550, null]);
    expect(Endpoint.parse('127.0.0.1:41234').toString(), '127.0.0.1:41234');
    expect(Endpoint.parse('127.0.0.1:41234/xy').toString(), '127.0.0.1:41234/xy');
  });
}
