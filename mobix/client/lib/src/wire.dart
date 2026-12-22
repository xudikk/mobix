// Mobix wire format: MessagePack values in length-prefixed frames.
// A control reference is the extension type 1 holding the control's id.

import 'dart:convert';
import 'dart:typed_data';

class Ref {
  final int id;
  const Ref(this.id);
  @override
  bool operator ==(Object other) => other is Ref && other.id == id;
  @override
  int get hashCode => id.hashCode;
  @override
  String toString() => 'Ref($id)';
}

class Reader {
  final Uint8List bytes;
  final ByteData data;
  int i = 0;

  Reader(this.bytes) : data = ByteData.sublistView(bytes);

  String _str(int n) {
    final s = utf8.decode(Uint8List.sublistView(bytes, i, i + n));
    i += n;
    return s;
  }

  List _list(int n) => List.generate(n, (_) => read(), growable: true);

  Map<String, dynamic> _map(int n) {
    final m = <String, dynamic>{};
    for (var k = 0; k < n; k++) {
      final key = read();
      m[key.toString()] = read();
    }
    return m;
  }

  /// In two halves: JavaScript has no 64-bit integers (a browser keeps 53 bits, enough for ids and dates).
  int _int64(int at, {required bool signed}) =>
      (signed ? data.getInt32(at) : data.getUint32(at)) * 0x100000000 + data.getUint32(at + 4);

  dynamic read() {
    final c = bytes[i++];
    if (c <= 0x7f) return c;
    if (c >= 0xe0) return c - 0x100;
    if (c >= 0xa0 && c <= 0xbf) return _str(c & 0x1f);
    if (c >= 0x90 && c <= 0x9f) return _list(c & 0x0f);
    if (c >= 0x80 && c <= 0x8f) return _map(c & 0x0f);
    switch (c) {
      case 0xc0:
        return null;
      case 0xc2:
        return false;
      case 0xc3:
        return true;
      case 0xcc:
        return bytes[i++];
      case 0xcd:
        i += 2;
        return data.getUint16(i - 2);
      case 0xce:
        i += 4;
        return data.getUint32(i - 4);
      case 0xcf:
        i += 8;
        return _int64(i - 8, signed: false);
      case 0xd0:
        i += 1;
        return data.getInt8(i - 1);
      case 0xd1:
        i += 2;
        return data.getInt16(i - 2);
      case 0xd2:
        i += 4;
        return data.getInt32(i - 4);
      case 0xd3:
        i += 8;
        return _int64(i - 8, signed: true);
      case 0xca:
        i += 4;
        return data.getFloat32(i - 4);
      case 0xcb:
        i += 8;
        return data.getFloat64(i - 8);
      case 0xd9:
        return _str(bytes[i++]);
      case 0xda:
        i += 2;
        return _str(data.getUint16(i - 2));
      case 0xdb:
        i += 4;
        return _str(data.getUint32(i - 4));
      case 0xc4:
        final n = bytes[i++];
        i += n;
        return Uint8List.sublistView(bytes, i - n, i);
      case 0xc5:
        i += 2;
        final n = data.getUint16(i - 2);
        i += n;
        return Uint8List.sublistView(bytes, i - n, i);
      case 0xc6:
        i += 4;
        final n = data.getUint32(i - 4);
        i += n;
        return Uint8List.sublistView(bytes, i - n, i);
      case 0xdc:
        i += 2;
        return _list(data.getUint16(i - 2));
      case 0xdd:
        i += 4;
        return _list(data.getUint32(i - 4));
      case 0xde:
        i += 2;
        return _map(data.getUint16(i - 2));
      case 0xdf:
        i += 4;
        return _map(data.getUint32(i - 4));
      case 0xd6:
        final kind = bytes[i++];
        i += 4;
        if (kind == 1) return Ref(data.getUint32(i - 4));
        return null;
    }
    throw FormatException('Unknown byte 0x${c.toRadixString(16)}');
  }
}

dynamic decode(Uint8List bytes) => Reader(bytes).read();

class _Writer {
  final BytesBuilder b = BytesBuilder(copy: false);

  void _u8(int v) => b.addByte(v);
  void _u16(int v) => b.add(Uint8List(2)..buffer.asByteData().setUint16(0, v));
  void _u32(int v) => b.add(Uint8List(4)..buffer.asByteData().setUint32(0, v));

  void write(dynamic v) {
    if (v == null) {
      _u8(0xc0);
    } else if (v is bool) {
      _u8(v ? 0xc3 : 0xc2);
    } else if (v is int && v.isFinite) {     // in a browser infinity counts as an int
      if (v >= 0 && v < 128) {
        _u8(v);
      } else if (v < 0 && v >= -32) {
        _u8(v & 0xff);
      } else {
        _u8(0xd3);
        b.add(Uint8List(8)..buffer.asByteData().setInt32(0, (v - v % 0x100000000) ~/ 0x100000000)
          ..buffer.asByteData().setUint32(4, v % 0x100000000));
      }
    } else if (v is Ref) {
      _u8(0xd6);
      _u8(1);
      _u32(v.id);
    } else if (v is double) {
      _u8(0xcb);
      b.add(Uint8List(8)..buffer.asByteData().setFloat64(0, v));
    } else if (v is String) {
      final s = utf8.encode(v);
      if (s.length < 32) {
        _u8(0xa0 | s.length);
      } else if (s.length <= 0xff) {
        _u8(0xd9);
        _u8(s.length);
      } else if (s.length <= 0xffff) {
        _u8(0xda);
        _u16(s.length);
      } else {
        _u8(0xdb);
        _u32(s.length);
      }
      b.add(s);
    } else if (v is Uint8List) {
      _u8(0xc6);
      _u32(v.length);
      b.add(v);
    } else if (v is List) {
      if (v.length < 16) {
        _u8(0x90 | v.length);
      } else {
        _u8(0xdd);
        _u32(v.length);
      }
      for (final x in v) {
        write(x);
      }
    } else if (v is Map) {
      if (v.length < 16) {
        _u8(0x80 | v.length);
      } else {
        _u8(0xdf);
        _u32(v.length);
      }
      v.forEach((k, x) {
        write(k.toString());
        write(x);
      });
    } else {
      write(v.toString());
    }
  }
}

Uint8List frame(dynamic value) {
  final w = _Writer()..write(value);
  final body = w.b.takeBytes();
  final out = Uint8List(4 + body.length);
  out.buffer.asByteData().setUint32(0, body.length);
  out.setRange(4, out.length, body);
  return out;
}

/// Cuts the byte stream into messages (4-byte big-endian length, then the body).
/// Incoming chunks wait as they came: a big message (fonts sent to a phone) is copied once
/// when it is complete, not once for every network chunk.
class FrameReader {
  final List<Uint8List> _chunks = [];
  int _have = 0;
  int _need = -1; // length of the message being received, -1 before its header

  int get buffered => _have;

  Uint8List _take(int n) {
    final out = Uint8List(n);
    var at = 0;
    while (at < n) {
      final c = _chunks.first;
      final k = c.length <= n - at ? c.length : n - at;
      out.setRange(at, at + k, c);
      at += k;
      if (k == c.length) {
        _chunks.removeAt(0);
      } else {
        _chunks[0] = Uint8List.sublistView(c, k);
      }
    }
    _have -= n;
    return out;
  }

  void add(Uint8List chunk, void Function(Uint8List body) onBody) {
    if (chunk.isEmpty) return;
    _chunks.add(chunk);
    _have += chunk.length;
    while (true) {
      if (_need < 0) {
        if (_have < 4) return;
        _need = ByteData.sublistView(_take(4)).getUint32(0);
      }
      if (_have < _need) return;
      final body = _take(_need);
      _need = -1;
      onBody(body);
    }
  }
}
