// Web pages and video inside a screen. On Android both are the phone's own (WebView, MediaPlayer), so they
// add nothing to the APK; in the preview window on a computer a card stands in for them.

import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'more.dart';
import 'node.dart';
import 'parse.dart';
import 'remote_assets.dart';

/// Fills its parent, or takes [fallback] of height in a screen that scrolls.
class _Sized extends StatelessWidget {
  final Node n;
  final double Function(double width) fallback;
  final Widget child;
  const _Sized({required this.n, required this.fallback, required this.child});

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final width = n.d('width') ?? (box.hasBoundedWidth ? box.maxWidth : 320.0);
        final tight = box.hasTightHeight ? box.maxHeight : null;
        final height = n.d('height') ?? tight ?? fallback(width);
        return SizedBox(width: width, height: height, child: child);
      });
}

class _StandIn extends StatelessWidget {
  final IconData icon;
  final String title;
  final String text;
  final Widget? action;
  const _StandIn(this.icon, this.title, this.text, [this.action]);

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    return Container(
      color: c.surfaceContainerHighest,
      alignment: Alignment.center,
      padding: const EdgeInsets.all(16),
      child: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, spacing: 6, children: [
          Icon(icon, size: 36, color: c.primary),
          Text(title, textAlign: TextAlign.center, style: const TextStyle(fontWeight: FontWeight.w600)),
          Text(text, textAlign: TextAlign.center, maxLines: 3, overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: 12, color: c.onSurfaceVariant)),
          ?action,
        ]),
      ),
    );
  }
}

// ------------------------------------------------------------------ web page
class WebViewNode extends StatefulWidget {
  final Node node;
  const WebViewNode(this.node, {super.key});

  @override
  State<WebViewNode> createState() => _WebViewNodeState();
}

class _WebViewNodeState extends State<WebViewNode> {
  MethodChannel? _channel;
  late dynamic _url = n['url'], _html = n['html'];
  Node get n => widget.node;

  @override
  void initState() {
    super.initState();
    n.addMethodHandler(_method);
    n.addListener(_changed);
  }

  @override
  void didUpdateWidget(WebViewNode old) {
    super.didUpdateWidget(old);
    if (old.node == n) return;
    old.node.removeMethodHandler(_method);
    old.node.removeListener(_changed);
    n.addMethodHandler(_method);
    n.addListener(_changed);
    _changed();
  }

  @override
  void dispose() {
    n.removeMethodHandler(_method);
    n.removeListener(_changed);
    _channel?.setMethodCallHandler(null);
    super.dispose();
  }

  /// Python gave the control another address (a refresh with the same one leaves the page alone).
  void _changed() {
    if (n['url'] == _url && n['html'] == _html) return;
    _url = n['url'];
    _html = n['html'];
    _channel?.invokeMethod('load', {'url': _url, 'html': _html});
    if (!Platform.isAndroid && mounted) setState(() {});
  }

  Future<dynamic> _method(String name, Map<String, dynamic> args) async => _channel?.invokeMethod(name, args);

  Future<dynamic> _event(MethodCall call) async {
    if (n.has(call.method)) n.fire(call.method, call.arguments);
  }

  @override
  Widget build(BuildContext context) {
    final Widget page;
    if (Platform.isAndroid) {
      page = AndroidView(
        viewType: 'mobix/webview',
        creationParams: {
          for (final k in const ['url', 'html', 'javascript', 'allowed_hosts', 'user_agent'])
            if (n[k] != null) k: n[k]
        },
        creationParamsCodec: const StandardMessageCodec(),
        gestureRecognizers: {Factory<OneSequenceGestureRecognizer>(EagerGestureRecognizer.new)},   // it scrolls itself
        onPlatformViewCreated: (id) =>
            _channel = MethodChannel('mobix/webview/$id')..setMethodCallHandler(_event),
      );
    } else {
      final url = n.s('url');
      page = _StandIn(Icons.public, 'A web page on the phone', url ?? 'HTML from your app',
          url == null ? null : TextButton(onPressed: () => openUrl(url), child: const Text('Open in the browser')));
    }
    return _Sized(n: n, fallback: (_) => 480, child: ClipRRect(borderRadius: parseRadius(n['border_radius']) ?? BorderRadius.zero, child: page));
  }
}

// ------------------------------------------------------------------ video
const _video = MethodChannel('mobix/video');
final Map<int, _VideoNodeState> _players = {};
bool _listening = false;

String clock(int ms) {
  final s = (ms / 1000).floor();
  String two(int v) => v.toString().padLeft(2, '0');
  return s >= 3600 ? '${s ~/ 3600}:${two(s ~/ 60 % 60)}:${two(s % 60)}' : '${s ~/ 60}:${two(s % 60)}';
}

class VideoNode extends StatefulWidget {
  final Node node;
  const VideoNode(this.node, {super.key});

  @override
  State<VideoNode> createState() => _VideoNodeState();
}

class _VideoNodeState extends State<VideoNode> {
  int? _id;
  int _opening = 0;         // which source is the current one: a slow older one must not win
  String? _src;
  String? _error;
  bool _ready = false, _playing = false, _buffering = false, _ended = false, _bar = true, _dragging = false;
  double _aspect = 0;
  int _duration = 0;
  final _position = ValueNotifier<int>(0);
  final _redraw = ValueNotifier<int>(0);      // for the full screen, which is another route
  Timer? _ticker, _hide;
  File? _temp;
  Node get n => widget.node;

  @override
  void initState() {
    super.initState();
    n.addMethodHandler(_method);
    n.addListener(_changed);
    _open();
  }

  @override
  void didUpdateWidget(VideoNode old) {
    super.didUpdateWidget(old);
    if (old.node == n) return;
    old.node.removeMethodHandler(_method);
    old.node.removeListener(_changed);
    n.addMethodHandler(_method);
    n.addListener(_changed);
    _changed();
  }

  @override
  void dispose() {
    n.removeMethodHandler(_method);
    n.removeListener(_changed);
    _opening++;
    _close();
    _ticker?.cancel();
    _hide?.cancel();
    super.dispose();
  }

  void _set(VoidCallback f) {
    if (!mounted) return;
    setState(f);
    _redraw.value++;
  }

  void _changed() {
    if (n.s('src') != _src) _open();
  }

  void _close() {
    final id = _id;
    _id = null;
    if (id != null) {
      _players.remove(id);
      _video.invokeMethod('dispose', {'id': id});
    }
    final t = _temp;
    _temp = null;
    if (t != null) t.delete().catchError((_) => t);
  }

  Future<String> _local(String src) async {
    if (src.startsWith('https://')) return src;
    if (src.startsWith('http://')) throw 'Android plays only https addresses';
    final assets = remoteAssets;
    if (assets == null) return File(src).isAbsolute ? src : '$assetsDir/${src.startsWith('/') ? src.substring(1) : src}';
    final bytes = await assets.get(src);          // Mobix Preview: the file is on the computer
    if (bytes == null) throw 'No video $src on the computer (or it is over 20 MB: the APK plays it)';
    final dot = src.lastIndexOf('.');
    final f = File('${Directory.systemTemp.path}/mobix-video-${identityHashCode(this)}${dot > 0 ? src.substring(dot) : ''}');
    await f.writeAsBytes(bytes);
    _temp = f;
    return f.path;
  }

  Future<void> _open() async {
    final turn = ++_opening;
    _close();
    _src = n.s('src');
    _error = null;
    _ready = _playing = _ended = false;
    _position.value = 0;
    if (!Platform.isAndroid || _src == null) {
      if (mounted) setState(() {});
      return;
    }
    if (!_listening) {
      _listening = true;
      _video.setMethodCallHandler((c) async {
        final a = c.arguments as Map;
        _players[a['id']]?._event(a['event'] as String, a['value']);
      });
    }
    try {
      final src = await _local(_src!);
      if (turn != _opening) return;
      final id = await _video.invokeMethod<int>('create',
          {'src': src, 'autoplay': n.b('autoplay'), 'loop': n.b('loop'), 'muted': n.b('muted')});
      if (turn != _opening) {
        _video.invokeMethod('dispose', {'id': id});
        return;
      }
      _players[id!] = this;
      _set(() => _id = id);
    } catch (e) {
      if (turn == _opening) _event('error', e is PlatformException ? (e.message ?? e.code) : e.toString());
    }
  }

  void _event(String name, dynamic v) {
    if (!mounted) return;
    switch (name) {
      case 'ready':
        _set(() {
          _ready = true;
          _duration = v['duration'] as int;
          final w = v['width'] as int, h = v['height'] as int;
          if (w > 0 && h > 0) _aspect = w / h;
        });
        if (n.has('load')) n.fire('load', _duration / 1000);
      case 'size':
        _set(() => _aspect = (v['width'] as int) / (v['height'] as int));
      case 'buffering':
        _set(() => _buffering = v == true);
      case 'playing':
        _set(() {
          _playing = v == true;
          _ended = false;
        });
        _tick();
        _hideSoon();
        if (n.has('change')) n.fire('change', _playing);
      case 'end':
        _set(() {
          _playing = false;
          _ended = true;
          _bar = true;
        });
        _tick();
        _position.value = _duration;
        if (n.has('end')) n.fire('end');
      case 'error':
        _set(() {
          _error = v?.toString() ?? 'The video can\'t be played';
          _playing = false;
        });
        _tick();
        if (n.has('error')) n.fire('error', _error);
    }
  }

  void _tick() {
    _ticker?.cancel();
    if (!_playing) return;
    _ticker = Timer.periodic(const Duration(milliseconds: 250), (_) async {
      final p = await _video.invokeMethod<int>('position', {'id': _id});
      if (mounted && !_dragging && p != null) _position.value = p;
    });
  }

  void _hideSoon() {
    _hide?.cancel();
    if (_playing) _hide = Timer(const Duration(seconds: 3), () => _set(() => _bar = !_playing));
  }

  void _toggle() {
    if (_id == null) return;
    if (_ended) _seek(0);
    _video.invokeMethod(_playing ? 'pause' : 'play', {'id': _id});
  }

  void _seek(num ms) {
    _ended = false;
    _position.value = ms.toInt();
    _video.invokeMethod('seek', {'id': _id, 'to': ms.toInt()});
  }

  Future<dynamic> _method(String name, Map<String, dynamic> args) async {
    if (_id == null) return;
    switch (name) {
      case 'play' || 'pause':
        await _video.invokeMethod(name, {'id': _id});
      case 'seek':
        _seek((args['to'] as num) * 1000);
      case 'volume':
        await _video.invokeMethod('volume', {'id': _id, 'to': args['to']});
    }
  }

  Future<void> _fullScreen() async {
    if (_aspect > 1) {
      SystemChrome.setPreferredOrientations([DeviceOrientation.landscapeLeft, DeviceOrientation.landscapeRight]);
    }
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
    await Navigator.of(context, rootNavigator: true).push(PageRouteBuilder<void>(
      pageBuilder: (_, _, _) => Scaffold(
        backgroundColor: Colors.black,
        body: ValueListenableBuilder(valueListenable: _redraw, builder: (c, _, _) => _picture(c, full: true)),
      ),
    ));
    SystemChrome.setPreferredOrientations([]);
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  }

  Widget _picture(BuildContext context, {bool full = false}) {
    final aspect = _aspect > 0 ? _aspect : (n.d('aspect_ratio') ?? 16 / 9);
    final poster = imageProvider(n.s('poster'));
    final showPoster = poster != null && !_playing && _position.value == 0;
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: !n.b('controls', true)
          ? null
          : () {
              _set(() => _bar = !_bar);
              _hideSoon();
            },
      child: Stack(fit: StackFit.expand, alignment: Alignment.center, children: [
        const ColoredBox(color: Colors.black),
        if (_id != null) Center(child: AspectRatio(aspectRatio: aspect, child: Texture(textureId: _id!))),
        if (showPoster) Image(image: poster, fit: BoxFit.cover, errorBuilder: (_, _, _) => const SizedBox.shrink()),
        if (_error != null)
          _StandIn(Icons.videocam_off_outlined, 'The video did not open', _error!,
              TextButton(onPressed: _open, child: const Icon(Icons.refresh)))
        else if (!_ready || _buffering)
          const Center(child: CircularProgressIndicator(color: Colors.white))
        else if (n.b('controls', true) && _bar)
          _controls(context, full),
      ]),
    );
  }

  Widget _controls(BuildContext context, bool full) => Stack(fit: StackFit.expand, children: [
        Center(
          child: IconButton.filled(
            iconSize: 36,
            style: IconButton.styleFrom(backgroundColor: Colors.black54, foregroundColor: Colors.white),
            onPressed: _toggle,
            icon: Icon(_ended ? Icons.replay : _playing ? Icons.pause : Icons.play_arrow),
          ),
        ),
        Align(
          alignment: Alignment.bottomCenter,
          child: Container(
            padding: const EdgeInsets.only(left: 12),
            decoration: const BoxDecoration(
                gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Colors.transparent, Colors.black87])),
            child: DefaultTextStyle(
              style: const TextStyle(color: Colors.white, fontSize: 12),
              child: ValueListenableBuilder(
                valueListenable: _position,
                builder: (_, pos, _) => Row(children: [
                  Text(clock(pos)),
                  Expanded(
                    child: _duration <= 0
                        ? const SizedBox(height: 48)       // a live stream has no length
                        : Slider(
                            value: pos.clamp(0, _duration).toDouble(),
                            max: _duration.toDouble(),
                            activeColor: Colors.white,
                            inactiveColor: Colors.white30,
                            onChangeStart: (_) => _dragging = true,
                            onChanged: (v) => _position.value = v.toInt(),
                            onChangeEnd: (v) {
                              _dragging = false;
                              _seek(v);
                              _hideSoon();
                            },
                          ),
                  ),
                  if (_duration > 0) Text(clock(_duration)),
                  IconButton(
                    color: Colors.white,
                    icon: Icon(full ? Icons.fullscreen_exit : Icons.fullscreen),
                    onPressed: () => full ? Navigator.of(context).pop() : _fullScreen(),
                  ),
                ]),
              ),
            ),
          ),
        ),
      ]);

  @override
  Widget build(BuildContext context) {
    final aspect = n.d('aspect_ratio') ?? (_aspect > 0 ? _aspect : 16 / 9);
    final Widget child;
    if (Platform.isAndroid) {
      child = _picture(context);
    } else {
      final poster = imageProvider(n.s('poster'));
      final src = n.s('src', '')!;
      child = poster != null
          ? Stack(fit: StackFit.expand, children: [
              Image(image: poster, fit: BoxFit.cover, errorBuilder: (_, _, _) => const ColoredBox(color: Colors.black)),
              const Center(child: Icon(Icons.play_circle, size: 56, color: Colors.white)),
            ])
          : _StandIn(Icons.play_circle_outline, 'A video on the phone', src,
              src.startsWith('https://') ? TextButton(onPressed: () => openUrl(src), child: const Text('Open in the browser')) : null);
    }
    return _Sized(
        n: n,
        fallback: (w) => w / aspect,
        child: ClipRRect(borderRadius: parseRadius(n['border_radius']) ?? BorderRadius.zero, child: child));
  }
}
