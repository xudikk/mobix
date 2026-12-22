// The app shell: connection to Python, theme, screens (views), dialogs, keys and the window.

import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'browser.dart';
import 'build.dart';
import 'more.dart';
import 'node.dart';
import 'os.dart';
import 'parse.dart';
import 'phone.dart';
import 'remote_assets.dart';
import 'theme.dart';
import 'transport.dart';
import 'wire.dart';
import 'window.dart';

/// Where to connect: `host:port`, with the run's pairing code after a slash
/// (`192.168.1.20:8550/k3m9qxa2fd`, or `mobix://192.168.1.20:8550/k3m9qxa2fd` from the QR code).
class Endpoint {
  final String host;
  final int port;
  final String? token;
  const Endpoint(this.host, this.port, this.token);

  static Endpoint parse(String text, {int defaultPort = 8550}) {
    var t = text.trim();
    for (final scheme in const ['mobix://', 'http://']) {
      if (t.startsWith(scheme)) t = t.substring(scheme.length);
    }
    String? token;
    final slash = t.indexOf('/');
    if (slash >= 0) {
      token = t.substring(slash + 1).replaceAll('/', '').trim();
      t = t.substring(0, slash);
    }
    final q = t.indexOf('?');
    if (q >= 0) t = t.substring(0, q);
    final colon = t.lastIndexOf(':');
    final host = colon > 0 ? t.substring(0, colon) : t;
    final port = colon > 0 ? int.tryParse(t.substring(colon + 1)) ?? defaultPort : defaultPort;
    return Endpoint(host, port, token == null || token.isEmpty ? null : token);
  }

  @override
  String toString() => token == null ? '$host:$port' : '$host:$port/$token';
}

const protocol = 1;

/// Connect and say hello. Tries again for a while: Python may still be starting.
Future<Connection> connect(String server,
    {int tries = 400, bool remote = false, String? token, String? device, Duration? timeout}) async {
  final at = Endpoint.parse(server);
  token ??= at.token;
  late Connection conn;
  for (var attempt = 0;; attempt++) {
    conn = Connection(at.host, at.port)..remote = remote;
    try {
      await conn.open(timeout ?? const Duration(seconds: 5));
      break;
    } catch (e) {
      if (attempt >= tries) rethrow;
      await Future.delayed(Duration(milliseconds: attempt < 100 ? 20 : 100));
    }
  }
  String? route;            // the screen of the notification that opened the app
  if (isAndroid) {
    try {
      route = await const MethodChannel('mobix/python').invokeMethod<String>('launchRoute');
    } catch (_) {}
  }
  final view = PlatformDispatcher.instance.views.first;
  final b = PlatformDispatcher.instance.platformBrightness;
  conn.send([
    'hello',
    {
      'protocol': protocol,
      'platform': systemName,
      'brightness': b == Brightness.dark ? 'dark' : 'light',
      'width': view.physicalSize.width / view.devicePixelRatio,
      'height': view.physicalSize.height / view.devicePixelRatio,
      'web': kIsWeb,
      'remote': remote,
      'token': ?token,
      'device': ?device,
      'route': ?route,
      'phone': true,          // understands ["c", 1, "phone", ...] (0.9)
    }
  ]);
  return conn;
}

class Connection {
  final String host;
  final int port;
  Transport? _transport;
  final _frames = FrameReader();
  void Function(dynamic msg)? _onMessage;
  final List<dynamic> _early = [];   // messages that came before the app's widgets were there to take them
  void Function()? onClosed;
  bool _closed = false;
  List? refused;               // ['x', reason, ...]: the computer said why it closes the connection
  int received = 0;            // messages so far
  bool remote = false;         // Mobix Preview over Wi-Fi: this phone can't read the computer's files

  Connection(this.host, this.port);

  bool get closed => _closed;

  /// Who takes the messages. A fast Python answers before Flutter has built its first frame: those
  /// messages are kept and handed over here, or the first screen would be lost and the app stay blank.
  set onMessage(void Function(dynamic msg)? take) {
    _onMessage = take;
    if (take == null) return;
    final waiting = List<dynamic>.of(_early);
    _early.clear();
    waiting.forEach(take);
  }

  Future<void> open([Duration timeout = const Duration(seconds: 5)]) async {
    _transport = await Transport.open(host, port, timeout, onData: _data, onDone: _gone);
  }

  void _gone() {
    if (_closed) return;
    _closed = true;
    onClosed?.call();
  }

  void _data(Uint8List chunk) {
    _frames.add(chunk, (body) {
      received++;
      deliver(decode(body));
    });
  }

  /// One message from Python, to the widgets or kept until they are there.
  void deliver(dynamic msg) {
    if (msg is List && msg.isNotEmpty && msg[0] == 'x') {
      refused = msg;
      return;
    }
    final take = _onMessage;
    take == null ? _early.add(msg) : take(msg);
  }

  void send(dynamic msg) {
    if (!_closed) _transport?.add(frame(msg));
  }

  void close() {
    _closed = true;
    _transport?.close();
  }
}

class MobixClient extends StatefulWidget {
  final Connection connection;
  final WindowSync window;
  final VoidCallback onClosed;
  const MobixClient({super.key, required this.connection, required this.window, required this.onClosed});

  @override
  State<MobixClient> createState() => _MobixClientState();
}

class _MobixClientState extends State<MobixClient> with WidgetsBindingObserver {
  late final Store store = Store(widget.connection.send);
  final _navigator = GlobalKey<NavigatorState>();
  final _messenger = GlobalKey<ScaffoldMessengerState>();
  final Set<int> _shownDialogs = {};
  final Map<int, Route> _dialogRoutes = {};
  final Set<Node> _watchedDialogs = {};
  final Set<int> _specials = {};     // open pickers and bottom sheets
  final Set<String> _loadedFonts = {};
  Node? _watchedPage;
  Node? _watchedWindow;
  bool _ready = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    HardwareKeyboard.instance.addHandler(_onKey);
    widget.connection.onMessage = _onMessage;
    widget.connection.onClosed = () {
      remoteAssets?.closed();
      widget.onClosed();
    };
    if (widget.connection.closed) WidgetsBinding.instance.addPostFrameCallback((_) => widget.onClosed());
    openRoute = (route) => store.page?.fire('open_route', route);
    remoteAssets = widget.connection.remote ? RemoteAssets(widget.connection.send) : null;
    store.addListener(_pageDefined);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    HardwareKeyboard.instance.removeHandler(_onKey);
    super.dispose();
  }

  void _onMessage(dynamic msg) {
    if (msg is! List || msg.isEmpty) return;
    switch (msg[0]) {
      case 'p':
        store.applyPatch(msg[1] as List, msg[2] as List, msg[3] as List);
        break;
      case 'a':
        if (msg.length > 2) remoteAssets?.answer(msg[1].toString(), msg[2]);
        break;
      case 'c':
        final node = store.nodes[msg[1]];
        final args = msg.length > 3 && msg[3] is Map ? Map<String, dynamic>.from(msg[3]) : <String, dynamic>{};
        if (node?.type == 'window') {
          widget.window.method(msg[2] as String);
        } else if (node?.type == 'page') {
          if (msg[2] == 'phone') {
            phoneRequest(args, remote: widget.connection.remote, send: widget.connection.send);
          } else {
            pageMethod(msg[2] as String, args);
          }
        } else {
          node?.invoke(msg[2] as String, args);
        }
        break;
    }
  }

  void _pageDefined() {
    final page = store.page;
    if (page == null) return;
    if (!identical(page, _watchedPage)) {
      _watchedPage?.removeListener(_pageChanged);
      _watchedPage = page;
      page.addListener(_pageChanged);
    }
    _pageChanged();
  }

  Future<void> _pageChanged() async {
    final page = store.page;
    if (page == null) return;
    final win = page.child('window');
    if (!identical(win, _watchedWindow)) {
      _watchedWindow?.removeListener(_windowChanged);
      _watchedWindow = win;
      win?.addListener(_windowChanged);
    }
    assetsDir = page.s('assets_dir', assetsDir)!;
    await _loadFonts(page);
    await widget.window.apply(page);
    final first = !_ready;
    if (mounted) setState(() => _ready = true);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (first) debugPrint('mobix: first screen drawn');
      _syncDialogs();
      widget.window.show();
    });
  }

  void _windowChanged() => widget.window.apply(store.page);

  Future<void> _loadFonts(Node page) async {
    final fonts = page['fonts'];
    if (fonts is! Map) return;
    await Future.wait([                          // together, so the first screen waits only for the slowest
      for (final e in fonts.entries)
        if (_loadedFonts.add('${e.key}=${e.value is Uint8List ? (e.value as Uint8List).length : e.value}')) _loadFont(e)
    ]);
  }

  Future<void> _loadFont(MapEntry e) async {
    try {
      final file = e.value;
      final src = file is Uint8List ? '' : file.toString();
      Uint8List bytes;
      if (file is Uint8List) {          // a phone or a browser: Python sent the file itself
        bytes = Uint8List.fromList(file);
      } else if (kIsWeb) {
        bytes = await browserFetch(src);
      } else if (src.startsWith('http')) {
        final client = HttpClient();
        final req = await client.getUrl(Uri.parse(src));
        final res = await req.close();
        bytes = Uint8List.fromList(await res.expand((x) => x).toList());
      } else {
        final path = File(src).isAbsolute ? src : '$assetsDir/$src';
        bytes = await File(path).readAsBytes();
      }
      final loader = FontLoader(e.key.toString())..addFont(Future.value(ByteData.sublistView(bytes)));
      await loader.load();
    } catch (err) {
      debugPrint('Font ${e.key} not loaded: $err');
    }
  }

  // ---------------------------------------------------------------- dialogs
  void _syncDialogs() {
    final page = store.page;
    if (page == null) return;
    final dialogs = page.children('dialogs');
    // Python opens and closes a dialog by its `open` property: listen to each one, not only to the page.
    for (final d in _watchedDialogs.difference(dialogs.toSet())) {
      d.removeListener(_dialogChanged);
      if (_shownDialogs.contains(d.id)) _hide(d);      // taken out of the page while open
    }
    for (final d in dialogs) {
      if (_watchedDialogs.add(d)) d.addListener(_dialogChanged);
    }
    _watchedDialogs.retainAll(dialogs);
    for (final d in dialogs) {
      final open = d['open'] == true;
      if (open && !_shownDialogs.contains(d.id)) {
        _shownDialogs.add(d.id);
        _show(d);
      } else if (!open && _shownDialogs.contains(d.id)) {
        _hide(d);
      }
    }
  }

  // After the whole patch, and with a frame of its own: a dialog's change alone redraws nothing.
  void _dialogChanged() {
    WidgetsBinding.instance
      ..addPostFrameCallback((_) {
        if (mounted) _syncDialogs();
      })
      ..scheduleFrame();
  }

  void _hide(Node d) {
    _shownDialogs.remove(d.id);
    final route = _dialogRoutes.remove(d.id);
    if (route != null && route.isActive) _navigator.currentState?.removeRoute(route);
    if (_specials.remove(d.id)) _navigator.currentState?.maybePop();
    if (d.type == 'snackbar') _messenger.currentState?.hideCurrentSnackBar();
  }

  void _show(Node d) {
    final ctx = _navigator.currentContext;
    if (ctx == null) return;
    final theme = Theme.of(ctx);
    final special = showSpecial(ctx, d, _navigator.currentState!, () {
      _specials.remove(d.id);
      if (_shownDialogs.remove(d.id)) d.fire('dismiss');
    });
    if (special) {
      _specials.add(d.id);
      return;
    }
    if (d.type == 'snackbar') {
      final ctl = _messenger.currentState?.showSnackBar(SnackBar(
        content: childOf(d, 'content') ?? const SizedBox.shrink(),
        duration: Duration(milliseconds: d.i('duration', 4000)!),
        backgroundColor: parseColor(d['bgcolor'], theme),
        behavior: d['behavior'] == 'floating' ? SnackBarBehavior.floating : null,
        action: d['action'] != null
            ? SnackBarAction(label: d.s('action')!, onPressed: () => d.fire('action'))
            : null,
      ));
      ctl?.closed.then((_) {
        _shownDialogs.remove(d.id);
        d.fire('dismiss');
      });
      return;
    }
    final route = DialogRoute(
      context: ctx,
      barrierDismissible: !d.b('modal'),
      builder: (_) => AlertDialog(
        title: childOf(d, 'title'),
        content: childOf(d, 'content'),
        actions: childrenOf(d, 'actions'),
        backgroundColor: parseColor(d['bgcolor'], theme),
      ),
    );
    _dialogRoutes[d.id] = route;
    _navigator.currentState?.push(route).then((_) {
      _dialogRoutes.remove(d.id);
      if (_shownDialogs.remove(d.id)) d.fire('dismiss');
    });
  }

  // ---------------------------------------------------------------- keys, brightness
  bool _onKey(KeyEvent e) {
    final page = store.page;
    if (page == null || e is! KeyDownEvent || !page.has('keyboard_event')) return false;
    final kb = HardwareKeyboard.instance;
    page.fire('keyboard_event', {
      'key': e.logicalKey.keyLabel.isNotEmpty ? e.logicalKey.keyLabel : e.logicalKey.debugName,
      'shift': kb.isShiftPressed,
      'ctrl': kb.isControlPressed,
      'alt': kb.isAltPressed,
      'meta': kb.isMetaPressed,
    });
    // Ctrl and + - 0 zoom the phone: a browser would zoom its page as well.
    return kIsWeb && (kb.isControlPressed || kb.isMetaPressed) && const {'+', '=', '-', '0'}.contains(e.logicalKey.keyLabel);
  }

  @override
  void didChangePlatformBrightness() {
    final b = WidgetsBinding.instance.platformDispatcher.platformBrightness;
    store.page?.fire('platform_brightness_change', b == Brightness.dark ? 'dark' : 'light');
    setState(() {});
  }

  // ---------------------------------------------------------------- build
  ThemeMode _mode(dynamic v) => v == 'light'
      ? ThemeMode.light
      : v == 'dark'
          ? ThemeMode.dark
          : ThemeMode.system;

  @override
  Widget build(BuildContext context) {
    final page = store.page;
    if (!_ready || page == null) return const SizedBox.shrink();
    final light = buildTheme(page['theme'], Brightness.light);
    final dark = buildTheme(page['dark_theme'] ?? page['theme'], Brightness.dark);
    final views = page.children('views');
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: page.s('title', 'Mobix')!,
      theme: light,
      darkTheme: dark,
      themeMode: _mode(page['theme_mode']),
      color: Colors.transparent,
      scaffoldMessengerKey: _messenger,
      home: views.isEmpty
          ? const SizedBox.shrink()
          : PopScope(
              // Android's back button: the app goes back a screen, or closes on the first one.
              canPop: false,
              onPopInvokedWithResult: (didPop, _) {
                if (didPop) return;
                if (page.children('views').length > 1) {
                  page.fire('view_pop', null);
                } else {
                  SystemNavigator.pop();
                }
              },
              child: Navigator(
              key: _navigator,
              pages: [for (final v in views) MaterialPage(key: ValueKey('view-${v.id}'), child: ViewNode(v))],
              onPopPage: (route, result) {
                page.fire('view_pop', null);
                return false;
              },
            )),
    );
  }
}

/// One screen: Scaffold with app bar, body column, bottom bar and floating button.
class ViewNode extends StatefulWidget {
  final Node node;
  const ViewNode(this.node, {super.key});

  @override
  State<ViewNode> createState() => _ViewNodeState();
}

class _ViewNodeState extends State<ViewNode> {
  @override
  void initState() {
    super.initState();
    widget.node.addListener(_changed);
  }

  @override
  void didUpdateWidget(ViewNode old) {
    super.didUpdateWidget(old);
    if (old.node != widget.node) {
      old.node.removeListener(_changed);
      widget.node.addListener(_changed);
    }
  }

  @override
  void dispose() {
    widget.node.removeListener(_changed);
    super.dispose();
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final n = widget.node;
    final theme = Theme.of(context);
    Widget body = Column(
      mainAxisAlignment: parseMainAxis(n['vertical_alignment']),
      crossAxisAlignment: parseCrossAxis(n['horizontal_alignment']),
      spacing: n.d('spacing', 10)!,
      children: flexChildren(n, 'controls'),
    );
    final scroll = n['scroll'];
    if (scroll != null) {
      body = SingleChildScrollView(child: body);
      if (scroll == 'hidden') {
        body = ScrollConfiguration(behavior: ScrollConfiguration.of(context).copyWith(scrollbars: false), child: body);
      } else if (scroll == 'always') {
        body = Scrollbar(thumbVisibility: true, child: body);
      }
    }
    Widget result = Scaffold(
      backgroundColor: parseColor(n['bgcolor'], theme) ?? theme.scaffoldBackgroundColor,
      appBar: nodeAppBar(n.child('appbar')),
      body: SizedBox.expand(child: Container(padding: parseInsets(n['padding'], const EdgeInsets.all(10)), child: body)),
      bottomNavigationBar: childOf(n, 'navigation_bar') ?? childOf(n, 'bottom_appbar'),
      floatingActionButton: childOf(n, 'floating_action_button'),
      drawer: childOf(n, 'drawer'),
      endDrawer: childOf(n, 'end_drawer'),
    );
    final deco = parseBoxDecoration(n['decoration'], theme);
    if (deco != null) result = Container(decoration: deco, child: result);
    return result;
  }
}
