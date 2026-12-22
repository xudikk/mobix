// The bytes between Python and the client: a plain socket, or a WebSocket in a browser.
// Both carry the same stream of framed messages (wire.dart).

export 'transport_io.dart' if (dart.library.js_interop) 'transport_web.dart';
