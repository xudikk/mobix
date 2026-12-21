import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:mobix_client/src/remote_assets.dart';

void main() {
  test('a picture is asked for once and shared by everyone waiting for it', () async {
    final sent = [];
    final assets = RemoteAssets(sent.add);
    final a = assets.get('img/logo.png');
    final b = assets.get('img/logo.png');
    expect(sent, [
      ['a', 'img/logo.png']
    ]);
    assets.answer('img/logo.png', Uint8List.fromList([1, 2, 3]));
    expect(await a, [1, 2, 3]);
    expect(await b, [1, 2, 3]);
    expect(await assets.get('img/logo.png'), [1, 2, 3]);
    expect(sent.length, 1);
  });

  test('a missing picture is asked for again later, and closing frees the waiters', () async {
    final sent = [];
    final assets = RemoteAssets(sent.add);
    final a = assets.get('x.png');
    assets.answer('x.png', null);
    expect(await a, isNull);
    final again = assets.get('x.png');
    expect(sent.length, 2);
    assets.closed();
    expect(await again, isNull);
  });
}
