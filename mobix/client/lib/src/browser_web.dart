import 'dart:js_interop';
import 'dart:typed_data';

@JS()
extension type _Window._(JSObject _) implements JSObject {
  external _Document get document;
  external int get innerWidth;
  external int get innerHeight;
  external int get outerWidth;
  external int get outerHeight;
  external void resizeTo(int width, int height);
  external void close();
  external JSAny? open(String url, String target, String features);
  external void mobixStopped();
  external JSPromise<_Response> fetch(String url);
}

extension type _Document._(JSObject _) implements JSObject {
  external set title(String v);
}

extension type _Response._(JSObject _) implements JSObject {
  external bool get ok;
  external int get status;
  external JSPromise<JSArrayBuffer> arrayBuffer();
}

@JS('window')
external _Window get _window;

void browserTitle(String title) => _window.document.title = title;

/// Makes the inside of the window [width] x [height]. Browsers allow it for an app window, not for a tab.
void browserResize(double width, double height) {
  final w = _window.outerWidth - _window.innerWidth + width.ceil();
  final h = _window.outerHeight - _window.innerHeight + height.ceil();
  _window.resizeTo(w, h);
}

bool browserOpen(String url) {
  _window.open(url, '_blank', 'noopener,noreferrer');
  return true;
}

/// A file from the internet (a font named by its address).
Future<Uint8List> browserFetch(String url) async {
  final r = await _window.fetch(url).toDart;
  if (!r.ok) throw StateError('$url answered ${r.status}');
  return (await r.arrayBuffer().toDart).toDart.asUint8List();
}

/// Python is gone: close the window, or say so where the browser doesn't let a page close itself.
void browserStopped() => _window.mobixStopped();
