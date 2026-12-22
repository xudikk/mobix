// The desktop window (the preview): size, frame, transparency, dragging. Not used on phones.

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:window_manager/window_manager.dart';

import 'browser.dart';
import 'node.dart';
import 'os.dart';
import 'parse.dart';

class WindowDrag extends StatelessWidget {
  final Widget child;
  const WindowDrag({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    if (!isDesktop) return child;
    return GestureDetector(
      behavior: HitTestBehavior.translucent,
      onPanStart: (_) => windowManager.startDragging(),
      child: child,
    );
  }
}

/// Some window calls don't exist on every system (no shadow switch on Linux): skip them quietly.
Future<void> _try(Future<dynamic> Function() call) async {
  try {
    await call();
  } catch (_) {}
}

class WindowSync {
  final Map<String, dynamic> _applied = {};
  bool shown = false;

  Future<void> init() async {
    if (!isDesktop) return;
    await _try(() => windowManager.ensureInitialized());
  }

  Future<void> apply(Node? page) async {
    if (page != null && kIsWeb) return _applyBrowser(page);
    if (!isDesktop || page == null) return;
    final w = page.child('window');
    final p = w?.props ?? const <String, dynamic>{};
    bool changed(String k, dynamic v) {
      if (_applied.containsKey(k) && _applied[k] == v) return false;
      _applied[k] = v;
      return true;
    }

    final title = page.s('title', 'Mobix')!;
    if (changed('title', title)) await _try(() => windowManager.setTitle(title));
    final frameless = p['frameless'] == true;
    if (changed('frameless', frameless) && frameless) await _try(() => windowManager.setAsFrameless());
    final hidden = p['title_bar_hidden'] == true;
    if (changed('title_bar_hidden', hidden) && !frameless) {
      await _try(() => windowManager.setTitleBarStyle(hidden ? TitleBarStyle.hidden : TitleBarStyle.normal,
          windowButtonVisibility: p['title_bar_buttons_hidden'] != true));
    }
    final bg = p['bgcolor'];
    if (changed('bgcolor', bg) && bg != null) {
      await _try(() => windowManager.setBackgroundColor(parseColor(bg, null, Colors.transparent)!));
    }
    if (changed('shadow', p['shadow']) && p['shadow'] is bool) await _try(() => windowManager.setHasShadow(p['shadow']));
    if (changed('resizable', p['resizable']) && p['resizable'] is bool) {
      await _try(() => windowManager.setResizable(p['resizable']));
    }
    if (changed('always_on_top', p['always_on_top']) && p['always_on_top'] is bool) {
      await _try(() => windowManager.setAlwaysOnTop(p['always_on_top']));
    }
    final width = toD(p['width']);
    final height = toD(p['height']);
    if ((width != null || height != null) && changed('size', '$width x $height')) {
      final now = await windowManager.getSize();
      await _try(() => windowManager.setSize(Size(width ?? now.width, height ?? now.height)));
    }
    if (changed('min', '${p['min_width']} ${p['min_height']}') && (p['min_width'] != null || p['min_height'] != null)) {
      await _try(() => windowManager.setMinimumSize(Size(toD(p['min_width'], 0)!, toD(p['min_height'], 0)!)));
    }
    final left = toD(p['left']);
    final top = toD(p['top']);
    if (left != null && top != null && changed('pos', '$left $top')) {
      await _try(() => windowManager.setPosition(Offset(left, top)));
    }
  }

  /// In a browser window only the title and the size are ours.
  void _applyBrowser(Node page) {
    final p = page.child('window')?.props ?? const <String, dynamic>{};
    final title = page.s('title', 'Mobix')!;
    if (_applied['title'] != title) browserTitle(_applied['title'] = title);
    final width = toD(p['width']), height = toD(p['height']);
    if (width == null || height == null) return;
    final size = '$width x $height';
    if (_applied['size'] != size) {
      _applied['size'] = size;
      browserResize(width, height);
    }
  }

  Future<void> show() async {
    if (!isDesktop || shown) return;
    shown = true;
    await _try(() => windowManager.show());
    await _try(() => windowManager.focus());
  }

  Future<void> method(String name) async {
    if (kIsWeb && name == 'close') return browserStopped();
    if (!isDesktop) return;
    switch (name) {
      case 'close':
        await _try(() => windowManager.destroy());
        break;
      case 'center':
        await _try(() => windowManager.center());
        break;
      case 'to_front':
        await _try(() => windowManager.focus());
        break;
    }
  }
}
