// Pictures of the project's assets folder for Mobix Preview: the phone has no access to the
// computer's files, so it asks Python for each picture once (["a", path]) and keeps it.

import 'dart:async';
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

class RemoteAssets {
  final void Function(dynamic msg) send;
  final Map<String, Future<Uint8List?>> _cache = {};
  final Map<String, Completer<Uint8List?>> _waiting = {};

  RemoteAssets(this.send);

  Future<Uint8List?> get(String path) => _cache.putIfAbsent(path, () {
        final c = Completer<Uint8List?>();
        _waiting[path] = c;
        send(['a', path]);
        return c.future;
      });

  /// Python's answer: ["a", path, bytes] (bytes is null when the file is missing or not allowed).
  void answer(String path, dynamic bytes) {
    final c = _waiting.remove(path);
    if (c == null || c.isCompleted) return;
    c.complete(bytes is Uint8List ? Uint8List.fromList(bytes) : null);
    if (bytes is! Uint8List) _cache.remove(path); // try again next time (it may be added later)
  }

  void closed() {
    for (final c in _waiting.values) {
      if (!c.isCompleted) c.complete(null);
    }
    _waiting.clear();
  }
}

/// Set while Mobix Preview shows an app from a computer.
RemoteAssets? remoteAssets;

class RemoteAssetImage extends ImageProvider<RemoteAssetImage> {
  final String path;
  const RemoteAssetImage(this.path);

  @override
  Future<RemoteAssetImage> obtainKey(ImageConfiguration configuration) => SynchronousFuture(this);

  @override
  ImageStreamCompleter loadImage(RemoteAssetImage key, ImageDecoderCallback decode) =>
      MultiFrameImageStreamCompleter(codec: _load(decode), scale: 1);

  Future<ui.Codec> _load(ImageDecoderCallback decode) async {
    final bytes = await (remoteAssets?.get(path) ?? Future.value(null));
    if (bytes == null || bytes.isEmpty) throw StateError('No picture $path on the computer');
    return decode(await ui.ImmutableBuffer.fromUint8List(bytes));
  }

  @override
  bool operator ==(Object other) => other is RemoteAssetImage && other.path == path;

  @override
  int get hashCode => path.hashCode;
}
