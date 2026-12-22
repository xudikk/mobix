// Turning nodes into Flutter widgets. Each node redraws on its own when Python changes it.

import 'dart:math' as math;

import 'package:flutter/gestures.dart';
import 'package:material_ui/material_ui.dart';

import 'canvas.dart';
import 'media.dart';
import 'more.dart';
import 'node.dart';
import 'parse.dart';
import 'shimmer.dart';
import 'theme.dart';
import 'window.dart';

/// Draws one node and keeps the result until the node (or the theme) changes,
/// so a parent redrawing does not redraw children that didn't change.
class NodeView extends StatefulWidget {
  final Node node;
  NodeView(this.node) : super(key: ValueKey(node.id));

  @override
  State<NodeView> createState() => _NodeViewState();
}

class _NodeViewState extends State<NodeView> {
  Widget? _cache;

  @override
  void initState() {
    super.initState();
    widget.node.addListener(_changed);
  }

  @override
  void didUpdateWidget(NodeView old) {
    super.didUpdateWidget(old);
    if (old.node != widget.node) {
      old.node.removeListener(_changed);
      widget.node.addListener(_changed);
      _cache = null;
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _cache = null;
  }

  @override
  void dispose() {
    widget.node.removeListener(_changed);
    super.dispose();
  }

  void _changed() {
    if (mounted) setState(() => _cache = null);
  }

  @override
  Widget build(BuildContext context) => _cache ??= buildNode(context, widget.node);
}

Widget? childOf(Node n, String name) {
  final c = n.child(name);
  return c == null || !c.visible ? null : NodeView(c);
}

List<Widget> childrenOf(Node n, String name) => [for (final c in n.children(name)) NodeView(c)];

/// Children of a Row/Column: `expand` becomes Expanded.
List<Widget> flexChildren(Node n, String name) => [
      for (final c in n.children(name))
        if (c['expand'] != null && c['expand'] != false && c['expand'] != 0)
          Expanded(flex: c['expand'] is num ? (c['expand'] as num).toInt() : 1, child: NodeView(c))
        else
          NodeView(c)
    ];

/// Children of a Stack: left/top/right/bottom become Positioned.
List<Widget> stackChildren(Node n) => [
      for (final c in n.children('controls'))
        if (c['left'] != null || c['top'] != null || c['right'] != null || c['bottom'] != null)
          Positioned(
              left: c.d('left'), top: c.d('top'), right: c.d('right'), bottom: c.d('bottom'), child: NodeView(c))
        else
          NodeView(c)
    ];

Widget buildNode(BuildContext context, Node n) {
  if (!n.visible) return const SizedBox.shrink();
  try {
    final w = _build(context, n);
    return _layout(context, n, w);
  } catch (e, st) {
    debugPrint('Error drawing ${n.type}#${n.id}: $e\n$st');
    return Container(
        color: const Color(0xFFB00020),
        padding: const EdgeInsets.all(4),
        child: Text('${n.type}: $e', style: const TextStyle(color: Colors.white, fontSize: 10)));
  }
}

// Common properties: opacity, tooltip, size, rotate, scale, offset (each one animated when asked).
Widget _layout(BuildContext context, Node n, Widget w) {
  const own = {'container', 'page', 'view', 'pagelet', 'appbar', 'navdest', 'window', 'snackbar', 'alertdialog'};
  if (own.contains(n.type)) {
    if (n.type == 'container') return _transforms(n, _opacity(n, _tooltip(n, w)));
    return w;
  }
  w = _tooltip(n, w);
  w = _opacity(n, w);
  if (n['width'] != null || n['height'] != null) {
    w = SizedBox(width: n.d('width'), height: n.d('height'), child: w);
  }
  return _transforms(n, w);
}

Widget _tooltip(Node n, Widget w) {
  final t = n['tooltip'];
  if (t is String && t.isNotEmpty) return Tooltip(message: t, child: w);
  return w;
}

Widget _opacity(Node n, Widget w) {
  final anim = parseAnim(n['animate_opacity']);
  final o = (n.d('opacity', 1)!).clamp(0.0, 1.0);
  if (anim != null) return AnimatedOpacity(opacity: o, duration: anim.duration, curve: anim.curve, child: w);
  if (o < 1) return Opacity(opacity: o, child: w);
  return w;
}

Widget _transforms(Node n, Widget w) {
  // rotate
  final r = n['rotate'];
  final ra = parseAnim(n['animate_rotation']);
  if (r != null || ra != null) {
    final angle = r is num ? r.toDouble() : (r is Map ? toD(r['angle'], 0)! : 0.0);
    final align = r is Map ? parseAlignment(r['alignment'], Alignment.center)! : Alignment.center;
    w = ra != null
        ? AnimatedRotation(turns: angle / (2 * math.pi), alignment: align, duration: ra.duration, curve: ra.curve, child: w)
        : Transform.rotate(angle: angle, alignment: align, child: w);
  }
  // scale
  final s = n['scale'];
  final sa = parseAnim(n['animate_scale']);
  if (s != null || sa != null) {
    double sx = 1, sy = 1;
    Alignment align = Alignment.center;
    if (s is num) {
      sx = sy = s.toDouble();
    } else if (s is Map) {
      final all = toD(s['scale']);
      sx = toD(s['scale_x'], all ?? 1)!;
      sy = toD(s['scale_y'], all ?? 1)!;
      align = parseAlignment(s['alignment'], Alignment.center)!;
    }
    if (sa != null && sx == sy) {
      w = AnimatedScale(scale: sx, alignment: align, duration: sa.duration, curve: sa.curve, child: w);
    } else {
      w = Transform(alignment: align, transform: Matrix4.diagonal3Values(sx, sy, 1), child: w);
    }
  }
  // offset (a fraction of the control's own size)
  final o = parseOffset(n['offset']);
  final oa = parseAnim(n['animate_offset']);
  if (o != null || oa != null) {
    w = oa != null
        ? AnimatedSlide(offset: o ?? Offset.zero, duration: oa.duration, curve: oa.curve, child: w)
        : FractionalTranslation(translation: o!, child: w);
  }
  return w;
}

Widget _scroll(Node n, Widget child, Axis axis) {
  final mode = n['scroll'];
  if (mode == null) return child;
  Widget w = SingleChildScrollView(scrollDirection: axis, child: child);
  if (mode == 'hidden') {
    w = ScrollConfiguration(behavior: const _NoBars(), child: w);
  } else if (mode == 'always' || mode == 'adaptive') {
    w = Scrollbar(thumbVisibility: true, child: w);
  }
  return w;
}

class _NoBars extends ScrollBehavior {
  const _NoBars();
  @override
  Widget buildScrollbar(BuildContext context, Widget child, ScrollableDetails details) => child;
  @override
  Set<PointerDeviceKind> get dragDevices => PointerDeviceKind.values.toSet();
}

Widget _build(BuildContext context, Node n) {
  final theme = Theme.of(context);
  switch (n.type) {
    case 'container':
      return _container(context, n, theme);
    case 'column':
      return _scroll(
          n,
          Column(
            mainAxisAlignment: parseMainAxis(n['alignment']),
            crossAxisAlignment: parseCrossAxis(n['horizontal_alignment']),
            mainAxisSize: n.b('tight') ? MainAxisSize.min : MainAxisSize.max,
            spacing: n.d('spacing', 10)!,
            children: flexChildren(n, 'controls'),
          ),
          Axis.vertical);
    case 'row':
      if (n.b('wrap')) {
        return Wrap(
            alignment: WrapAlignment.values.byName(parseMainAxis(n['alignment']).name),
            spacing: n.d('spacing', 10)!,
            runSpacing: n.d('run_spacing', 10)!,
            children: childrenOf(n, 'controls'));
      }
      return _scroll(
          n,
          Row(
            mainAxisAlignment: parseMainAxis(n['alignment']),
            crossAxisAlignment: parseCrossAxis(n['vertical_alignment'], CrossAxisAlignment.center),
            mainAxisSize: n.b('tight') ? MainAxisSize.min : MainAxisSize.max,
            spacing: n.d('spacing', 10)!,
            children: n['scroll'] != null ? childrenOf(n, 'controls') : flexChildren(n, 'controls'),
          ),
          Axis.horizontal);
    case 'stack':
      return Stack(
        alignment: parseAlignment(n['alignment'], AlignmentDirectional.topStart.resolve(TextDirection.ltr))!,
        fit: n['fit'] == 'expand' ? StackFit.expand : StackFit.loose,
        clipBehavior: parseClip(n['clip_behavior'], Clip.hardEdge),
        children: stackChildren(n),
      );
    case 'listview':
      final items = childrenOf(n, 'controls');
      final h = n['horizontal'] == true;
      final lv = ListView(
        scrollDirection: h ? Axis.horizontal : Axis.vertical,
        padding: parseInsets(n['padding']),
        shrinkWrap: n.b('shrink_wrap'),
        children: [
          for (var i = 0; i < items.length; i++) ...[
            if (i > 0 && (n.d('spacing', 0)! > 0)) SizedBox(width: h ? n.d('spacing') : null, height: h ? null : n.d('spacing')),
            items[i]
          ]
        ],
      );
      return lv;
    case 'gridview':
      return GridView.count(
        crossAxisCount: n.i('runs_count', 1)!,
        mainAxisSpacing: n.d('spacing', 10)!,
        crossAxisSpacing: n.d('run_spacing', 10)!,
        childAspectRatio: n.d('child_aspect_ratio', 1)!,
        padding: parseInsets(n['padding']),
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        children: childrenOf(n, 'controls'),
      );
    case 'divider':
      return Divider(
          height: n.d('height'),
          thickness: n.d('thickness'),
          color: parseColor(n['color'], theme),
          indent: n.d('leading_indent'),
          endIndent: n.d('trailing_indent'));
    case 'vdivider':
      return VerticalDivider(width: n.d('width'), thickness: n.d('thickness'), color: parseColor(n['color'], theme));
    case 'safearea':
      return SafeArea(child: childOf(n, 'content') ?? const SizedBox.shrink());
    case 'card':
      return Card(
        color: parseColor(n['bgcolor'], theme),
        elevation: n.d('elevation'),
        margin: parseInsets(n['margin']),
        shape: parseShape(n['shape'], theme),
        clipBehavior: parseClip(n['clip_behavior'], Clip.none),
        child: childOf(n, 'content'),
      );
    case 'placeholder':
      return Placeholder(child: childOf(n, 'content'));
    case 'transparentpointer':
      return childOf(n, 'content') ?? const SizedBox.shrink();
    case 'windowdragarea':
      return WindowDrag(child: childOf(n, 'content') ?? const SizedBox.shrink());
    case 'hero':
      return Hero(tag: n.s('tag', '')!, child: childOf(n, 'content') ?? const SizedBox.shrink());
    case 'shimmer':
      return Shimmer(
        baseColor: parseColor(n['base_color'], theme, const Color(0xFFE0E0E0))!,
        highlightColor: parseColor(n['highlight_color'], theme, const Color(0xFFF5F5F5))!,
        period: Duration(milliseconds: n.i('period', 1500)!),
        child: childOf(n, 'content') ?? const SizedBox.shrink(),
      );
    case 'animatedswitcher':
      return AnimatedSwitcher(
        duration: Duration(milliseconds: n.i('duration', 1000)!),
        reverseDuration: Duration(milliseconds: n.i('reverse_duration', n.i('duration', 1000))!),
        switchInCurve: parseCurve(n['switch_in_curve']),
        switchOutCurve: parseCurve(n['switch_out_curve']),
        transitionBuilder: (child, anim) {
          switch (n['transition']) {
            case 'rotation':
              return RotationTransition(turns: anim, child: child);
            case 'scale':
              return ScaleTransition(scale: anim, child: child);
            default:
              return FadeTransition(opacity: anim, child: child);
          }
        },
        child: childOf(n, 'content') ?? const SizedBox.shrink(),
      );
    case 'gesturedetector':
      return _gesture(n);
    case 'pageview':
      return PageViewNode(n);
    case 'text':
      return _text(context, n, theme);
    case 'icon':
      final icon = parseIcon(n['icon']);
      return Icon(icon ?? Icons.help_outline, size: n.d('size'), color: parseColor(n['color'], theme));
    case 'image':
      final p = imageProvider(n.s('src'));
      if (p == null) return const SizedBox.shrink();
      Widget img = Image(
        image: p,
        width: n.d('width'),
        height: n.d('height'),
        fit: parseFit(n['fit']),
        errorBuilder: (c, e, s) => const Icon(Icons.broken_image_outlined),
      );
      final br = parseRadius(n['border_radius']);
      if (br != null) img = ClipRRect(borderRadius: br, child: img);
      return img;
    case 'circleavatar':
      return CircleAvatar(
        radius: n.d('radius'),
        backgroundColor: parseColor(n['bgcolor'], theme),
        foregroundColor: parseColor(n['color'], theme),
        backgroundImage: imageProvider(n.s('background_image_src')),
        foregroundImage: imageProvider(n.s('foreground_image_src')),
        child: childOf(n, 'content'),
      );
    case 'progressbar':
      return LinearProgressIndicator(
        value: n.d('value'),
        color: parseColor(n['color'], theme),
        backgroundColor: parseColor(n['bgcolor'], theme),
        minHeight: n.d('bar_height'),
        borderRadius: parseRadius(n['border_radius'], BorderRadius.zero)!,
      );
    case 'progressring':
      return CircularProgressIndicator(
          value: n.d('value'), color: parseColor(n['color'], theme), strokeWidth: n.d('stroke_width', 4)!);
    case 'button':
    case 'filledbutton':
    case 'filledtonalbutton':
    case 'outlinedbutton':
    case 'textbutton':
      return _button(context, n, theme);
    case 'iconbutton':
      final icon = parseIcon(n['icon']);
      return IconButton(
        icon: childOf(n, 'content') ?? Icon(icon ?? Icons.help_outline),
        iconSize: n.d('icon_size'),
        color: parseColor(n['icon_color'], theme),
        tooltip: n.s('tooltip'),
        onPressed: n.disabled ? null : () => n.fire('click'),
      );
    case 'fab':
      final icon = parseIcon(n['icon']);
      final text = n.s('text');
      final content = childOf(n, 'content');
      return FloatingActionButton(
        onPressed: n.disabled ? null : () => n.fire('click'),
        backgroundColor: parseColor(n['bgcolor'], theme),
        foregroundColor: parseColor(n['foreground_color'], theme),
        shape: parseShape(n['shape'], theme),
        mini: n.b('mini'),
        tooltip: n.s('tooltip'),
        heroTag: null,
        child: content ??
            (icon != null && text != null
                ? Row(mainAxisSize: MainAxisSize.min, spacing: 8, children: [Icon(icon), Text(text)])
                : icon != null
                    ? Icon(icon)
                    : Text(text ?? '')),
      );
    case 'chip':
      return Chip(label: childOf(n, 'label') ?? Text(n.s('label', '')!));
    case 'textfield':
      return TextFieldNode(n);
    case 'switch':
      return _switch(context, n, theme);
    case 'checkbox':
      return CheckboxNode(n);
    case 'slider':
      return Slider(
        value: n.d('value', 0)!,
        min: n.d('min', 0)!,
        max: n.d('max', 1)!,
        divisions: n.i('divisions'),
        activeColor: parseColor(n['active_color'], theme),
        onChanged: n.disabled
            ? null
            : (v) {
                n.props['value'] = v;
                n.fire('change', {'value': v});
                n.changed({'value'});
              },
      );
    case 'dropdown':
      return DropdownNode(n);
    case 'listtile':
      return ListTile(
        leading: childOf(n, 'leading') ??
        ((Scaffold.maybeOf(context)?.hasDrawer ?? false) ? const DrawerButton() : null),
        title: childOf(n, 'title') ?? (n['title'] is String ? Text(n.s('title')!) : null),
        subtitle: childOf(n, 'subtitle') ?? (n['subtitle'] is String ? Text(n.s('subtitle')!) : null),
        trailing: childOf(n, 'trailing'),
        dense: n['dense'] is bool ? n['dense'] : null,
        selected: n.b('selected'),
        contentPadding: parseInsets(n['content_padding']),
        onTap: n.has('click') ? () => n.fire('click') : null,
        onLongPress: n.has('long_press') ? () => n.fire('long_press') : null,
      );
    case 'appbar':
      return appBar(context, n, theme);
    case 'navigationbar':
      return _navBar(context, n, theme);
    case 'bottomappbar':
      return BottomAppBar(
        color: parseColor(n['bgcolor'], theme),
        elevation: n.d('elevation'),
        padding: parseInsets(n['padding']),
        height: n.d('height'),
        shadowColor: parseColor(n['shadow_color'], theme),
        child: childOf(n, 'content'),
      );
    case 'pagelet':
      return _pagelet(context, n, theme);
    case 'canvas':
      return CanvasNode(n);
    case 'radio':
      return radio(n, theme);
    case 'radiogroup':
      return RadioGroupNode(n);
    case 'badge':
      return badge(n, theme);
    case 'navdrawer':
      return Builder(builder: (c) => navDrawer(c, n, theme));
    case 'tabs':
      return TabsNode(n);
    case 'webview':
      return WebViewNode(n);
    case 'video':
      return VideoNode(n);
  }
  return Container(
    padding: const EdgeInsets.all(6),
    color: const Color(0x22FF0000),
    child: Text('Mobix client can\'t draw "${n.type}" yet', style: const TextStyle(fontSize: 11)),
  );
}

// ------------------------------------------------------------------ container
Widget _container(BuildContext context, Node n, ThemeData theme) {
  final radius = parseRadius(n['border_radius']);
  final decoration = BoxDecoration(
    color: parseColor(n['bgcolor'], theme),
    gradient: parseGradient(n['gradient'], theme),
    borderRadius: n['shape'] == 'circle' ? null : radius,
    border: parseBorder(n['border'], theme),
    boxShadow: parseShadows(n['shadow'], theme),
    image: parseDecorationImage(n['image']),
    shape: n['shape'] == 'circle' ? BoxShape.circle : BoxShape.rectangle,
  );
  final clip = parseClip(n['clip_behavior'], radius != null ? Clip.antiAlias : Clip.none);
  final content = childOf(n, 'content');
  final anim = parseAnim(n['animate']);
  final padding = parseInsets(n['padding']);
  final margin = parseInsets(n['margin']);
  final alignment = parseAlignment(n['alignment']);
  final width = n.d('width');
  final height = n.d('height');
  final onClick = n.has('click');
  final onLong = n.has('long_press');
  final onHover = n.has('hover');
  final ink = n.b('ink') && (onClick || onLong);

  Widget? inner = content;
  if (ink) {
    inner = Material(
      color: Colors.transparent,
      borderRadius: radius,
      child: InkWell(
        onTap: onClick ? () => n.fire('click') : null,
        onLongPress: onLong ? () => n.fire('long_press') : null,
        borderRadius: radius,
        child: Container(padding: padding, alignment: alignment, child: content),
      ),
    );
  }
  Widget w = anim != null
      ? AnimatedContainer(
          duration: anim.duration,
          curve: anim.curve,
          width: width,
          height: height,
          padding: ink ? null : padding,
          margin: margin,
          alignment: ink ? null : alignment,
          decoration: decoration,
          clipBehavior: clip,
          onEnd: n.has('animation_end') ? () => n.fire('animation_end', 'container') : null,
          child: inner,
        )
      : Container(
          width: width,
          height: height,
          padding: ink ? null : padding,
          margin: margin,
          alignment: ink ? null : alignment,
          decoration: decoration,
          clipBehavior: clip,
          child: inner,
        );
  final sizeAnim = parseAnim(n['animate_size']);
  if (sizeAnim != null) {
    w = AnimatedSize(duration: sizeAnim.duration, curve: sizeAnim.curve, alignment: Alignment.centerLeft, child: w);
  }
  if (!ink && (onClick || onLong || onHover) && !n.disabled) {
    w = MouseRegion(
      cursor: onClick ? SystemMouseCursors.click : MouseCursor.defer,
      onEnter: onHover ? (_) => n.fire('hover', true) : null,
      onExit: onHover ? (_) => n.fire('hover', false) : null,
      child: GestureDetector(
        onTap: onClick ? () => n.fire('click') : null,
        onLongPress: onLong ? () => n.fire('long_press') : null,
        child: w,
      ),
    );
  }
  final blur = parseBlur(n['blur']);
  if (blur != null) {
    w = radius != null
        ? ClipRRect(borderRadius: radius, child: BackdropFilter(filter: blur, child: w))
        : ClipRect(child: BackdropFilter(filter: blur, child: w));
  }
  return w;
}

// ------------------------------------------------------------------ text
TextStyle textStyleOf(BuildContext context, Node n, ThemeData theme) {
  var style = parseTextStyle(n['style'], theme);
  final themed = themeTextStyle(n['theme_style'], theme);
  if (style == null && themed != null) {
    style = themed;
  } else if (style != null && themed != null) {
    style = themed.merge(style);
  }
  final weight = n['weight'];
  return (style ?? const TextStyle()).copyWith(
    overflow: parseOverflow(n['overflow']),
    fontSize: n.d('size'),
    fontWeight: parseWeight(weight),
    fontStyle: n.b('italic') ? FontStyle.italic : null,
    fontFamily: n.s('font_family'),
    fontVariations: weightVariation(weight) ?? const [],
    color: parseColor(n['color'], theme),
    backgroundColor: parseColor(n['bgcolor'], theme),
  );
}

Widget _text(BuildContext context, Node n, ThemeData theme) {
  final style = textStyleOf(context, n, theme);
  final value = n.s('value', '')!;
  if (n['spans'] is List && (n['spans'] as List).isNotEmpty) return RichTextNode(n, style);
  if (n.b('selectable')) {
    return SelectableText(value, style: style, maxLines: n.i('max_lines'), textAlign: parseTextAlign(n['text_align']));
  }
  return Text(
    value,
    style: style,
    maxLines: n.i('max_lines'),
    softWrap: !n.b('no_wrap'),
    textAlign: parseTextAlign(n['text_align']),
    overflow: style.overflow,
  );
}

// ------------------------------------------------------------------ buttons
Widget _button(BuildContext context, Node n, ThemeData theme) {
  final style = _buttonStyle(n, theme);
  final icon = parseIcon(n['icon']);
  final iconW = icon != null ? Icon(icon, color: parseColor(n['icon_color'], theme)) : null;
  final label = childOf(n, 'content') ?? Text(n.s('text', '')!);
  final onPressed = n.disabled ? null : () => n.fire('click');
  final onLong = n.has('long_press') ? () => n.fire('long_press') : null;
  switch (n.type) {
    case 'filledbutton':
      return iconW != null
          ? FilledButton.icon(onPressed: onPressed, onLongPress: onLong, style: style, icon: iconW, label: label)
          : FilledButton(onPressed: onPressed, onLongPress: onLong, style: style, child: label);
    case 'filledtonalbutton':
      return iconW != null
          ? FilledButton.tonalIcon(onPressed: onPressed, onLongPress: onLong, style: style, icon: iconW, label: label)
          : FilledButton.tonal(onPressed: onPressed, onLongPress: onLong, style: style, child: label);
    case 'outlinedbutton':
      return iconW != null
          ? OutlinedButton.icon(onPressed: onPressed, onLongPress: onLong, style: style, icon: iconW, label: label)
          : OutlinedButton(onPressed: onPressed, onLongPress: onLong, style: style, child: label);
    case 'textbutton':
      return iconW != null
          ? TextButton.icon(onPressed: onPressed, onLongPress: onLong, style: style, icon: iconW, label: label)
          : TextButton(onPressed: onPressed, onLongPress: onLong, style: style, child: label);
    default:
      return iconW != null
          ? ElevatedButton.icon(onPressed: onPressed, onLongPress: onLong, style: style, icon: iconW, label: label)
          : ElevatedButton(onPressed: onPressed, onLongPress: onLong, style: style, child: label);
  }
}

ButtonStyle? _buttonStyle(Node n, ThemeData theme) {
  ButtonStyle? s = buttonStyleOf(n['style'], theme);
  final color = parseColor(n['color'], theme);
  final bg = parseColor(n['bgcolor'], theme);
  if (color != null || bg != null) {
    final extra = ButtonStyle(
      foregroundColor: color != null ? WidgetStatePropertyAll(color) : null,
      backgroundColor: bg != null ? WidgetStatePropertyAll(bg) : null,
    );
    s = s == null ? extra : s.merge(extra);
  }
  return s;
}

// ------------------------------------------------------------------ gestures
Widget _gesture(Node n) {
  final child = childOf(n, 'content') ?? const SizedBox.shrink();
  Map<String, dynamic> pos(Offset local, Offset global) =>
      {'local_x': local.dx, 'local_y': local.dy, 'global_x': global.dx, 'global_y': global.dy};
  Widget w = GestureDetector(
    behavior: HitTestBehavior.translucent,
    onTap: n.has('tap') ? () => n.fire('tap') : null,
    onTapDown: n.has('tap_down') ? (d) => n.fire('tap_down', pos(d.localPosition, d.globalPosition)) : null,
    onTapUp: n.has('tap_up') ? (d) => n.fire('tap_up', pos(d.localPosition, d.globalPosition)) : null,
    onTapCancel: n.has('tap_cancel') ? () => n.fire('tap_cancel') : null,
    onDoubleTap: n.has('double_tap') ? () => n.fire('double_tap') : null,
    onLongPress: n.has('long_press') ? () => n.fire('long_press') : null,
    onLongPressStart: n.has('long_press_start')
        ? (d) => n.fire('long_press_start', pos(d.localPosition, d.globalPosition))
        : null,
    onPanUpdate: n.has('pan_update')
        ? (d) => n.fire('pan_update', {...pos(d.localPosition, d.globalPosition), 'dx': d.delta.dx, 'dy': d.delta.dy})
        : null,
    child: child,
  );
  final cursor = n['mouse_cursor'];
  if (cursor == 'click') w = MouseRegion(cursor: SystemMouseCursors.click, child: w);
  final press = n.d('press_scale');
  if (press != null) w = PressScale(scale: press, child: w);
  return w;
}

/// A soft press played on the phone itself: the child shrinks while the finger is down.
/// Python only hears the tap, so the answer to the finger never waits for a message.
class PressScale extends StatefulWidget {
  final double scale;
  final Widget child;
  const PressScale({super.key, required this.scale, required this.child});

  @override
  State<PressScale> createState() => _PressScaleState();
}

class _PressScaleState extends State<PressScale> {
  bool _down = false;

  void _set(bool v) {
    if (_down != v && mounted) setState(() => _down = v);
  }

  @override
  Widget build(BuildContext context) {
    // A Listener sees the finger without taking part in the gesture arena, so the tap still
    // goes to the GestureDetector inside and scrolling still wins over a press.
    return Listener(
      onPointerDown: (_) => _set(true),
      onPointerUp: (_) => _set(false),
      onPointerCancel: (_) => _set(false),
      onPointerMove: (e) {
        // The finger slid off (or the list started to scroll it away): let go.
        final size = context.size;
        if (_down && size != null && !(Offset.zero & size).contains(e.localPosition)) _set(false);
      },
      child: AnimatedScale(
        scale: _down ? widget.scale : 1,
        duration: const Duration(milliseconds: 140),
        curve: Curves.easeOut,
        child: widget.child,
      ),
    );
  }
}

// ------------------------------------------------------------------ switch
Widget _switch(BuildContext context, Node n, ThemeData theme) {
  final sw = Switch(
    value: n.b('value'),
    activeThumbColor: parseColor(n['active_color'], theme),
    activeTrackColor: parseColor(n['active_track_color'], theme),
    inactiveThumbColor: parseColor(n['inactive_thumb_color'], theme),
    inactiveTrackColor: parseColor(n['inactive_track_color'], theme),
    onChanged: n.disabled
        ? null
        : (v) {
            n.props['value'] = v;
            n.changed({'value'});
            n.fire('change', {'value': v});
          },
  );
  final label = n.s('label');
  if (label == null) return sw;
  return Row(mainAxisSize: MainAxisSize.min, children: [sw, const SizedBox(width: 8), Flexible(child: Text(label))]);
}

// ------------------------------------------------------------------ navigation bar
Widget _navBar(BuildContext context, Node n, ThemeData theme) {
  final dests = n.children('destinations');
  return NavigationBar(
    selectedIndex: n.i('selected_index', 0)!.clamp(0, math.max(0, dests.length - 1)),
    backgroundColor: parseColor(n['bgcolor'], theme),
    indicatorColor: parseColor(n['indicator_color'], theme),
    elevation: n.d('elevation'),
    height: n.d('height'),
    onDestinationSelected: (i) {
      n.props['selected_index'] = i;
      n.changed({'selected_index'});
      n.fire('change', {'selected_index': i});
    },
    destinations: [
      for (final d in dests)
        NavigationDestination(
          icon: d.child('icon') != null ? NodeView(d.child('icon')!) : Icon(parseIcon(d['icon']) ?? Icons.circle_outlined),
          selectedIcon: d.child('selected_icon') != null
              ? NodeView(d.child('selected_icon')!)
              : (d['selected_icon'] != null ? Icon(parseIcon(d['selected_icon'])) : null),
          label: d.s('label', '')!,
        ),
    ],
  );
}

// ------------------------------------------------------------------ app bar
PreferredSizeWidget appBar(BuildContext context, Node n, ThemeData theme) {
  final h = n.d('toolbar_height');
  return AppBar(
    leading: childOf(n, 'leading') ??
        ((Scaffold.maybeOf(context)?.hasDrawer ?? false) ? const DrawerButton() : null),
    leadingWidth: n.d('leading_width'),
    automaticallyImplyLeading: n.b('automatically_imply_leading', true),
    title: childOf(n, 'title'),
    centerTitle: n['center_title'] is bool ? n['center_title'] : null,
    toolbarHeight: h,
    backgroundColor: parseColor(n['bgcolor'], theme),
    foregroundColor: parseColor(n['color'], theme),
    elevation: n.d('elevation'),
    scrolledUnderElevation: n.d('elevation_on_scroll'),
    titleSpacing: n.d('title_spacing'),
    actions: n['actions'] is List ? childrenOf(n, 'actions') : null,
    actionsPadding: parseInsets(n['actions_padding']),
    shadowColor: parseColor(n['shadow_color'], theme),
  );
}

// ------------------------------------------------------------------ pagelet (a screen inside the preview)
Widget _pagelet(BuildContext context, Node n, ThemeData theme) {
  final bar = n.child('appbar');
  final nav = childOf(n, 'navigation_bar') ?? childOf(n, 'bottom_appbar');
  return Scaffold(
    backgroundColor: parseColor(n['bgcolor'], theme),
    appBar: bar != null && bar.visible ? _NodeAppBar(bar) : null,
    body: childOf(n, 'content'),
    bottomNavigationBar: nav,
    floatingActionButton: childOf(n, 'floating_action_button'),
    drawer: childOf(n, 'drawer'),
    endDrawer: childOf(n, 'end_drawer'),
  );
}

/// An app bar node that redraws on its own (Scaffold needs a PreferredSizeWidget).
class _NodeAppBar extends StatelessWidget implements PreferredSizeWidget {
  final Node node;
  const _NodeAppBar(this.node);

  @override
  Size get preferredSize => Size.fromHeight(node.d('toolbar_height') ?? kToolbarHeight);

  @override
  Widget build(BuildContext context) => NodeView(node);
}

PreferredSizeWidget? nodeAppBar(Node? bar) => bar != null && bar.visible ? _NodeAppBar(bar) : null;

// ------------------------------------------------------------------ stateful inputs
class TextFieldNode extends StatefulWidget {
  final Node node;
  const TextFieldNode(this.node, {super.key});

  @override
  State<TextFieldNode> createState() => _TextFieldNodeState();
}

class _TextFieldNodeState extends State<TextFieldNode> {
  late final TextEditingController _ctl;
  late final FocusNode _focus;
  bool _reveal = false;

  Node get n => widget.node;

  @override
  void initState() {
    super.initState();
    _ctl = TextEditingController(text: n.s('value', '') ?? '');
    _focus = FocusNode();
    _focus.addListener(() {
      if (!_focus.hasFocus && n.has('blur')) n.fire('blur', {'value': _ctl.text});
      if (_focus.hasFocus && n.has('focus')) n.fire('focus', {'value': _ctl.text});
    });
    n.addMethodHandler(_method);
    if (n.b('autofocus')) WidgetsBinding.instance.addPostFrameCallback((_) => _focus.requestFocus());
  }

  Future<dynamic> _method(String name, Map<String, dynamic> args) async {
    if (name == 'focus') _focus.requestFocus();
  }

  @override
  void dispose() {
    n.removeMethodHandler(_method);
    _ctl.dispose();
    _focus.dispose();
    super.dispose();
  }

  String? _error() {
    final e = n['error'] is String ? n.s('error') : n.s('error_text');
    return (e == null || e.isEmpty) ? null : e;
  }

  TextInputType? _keyboard() {
    switch (n['keyboard_type']) {
      case 'number':
        return const TextInputType.numberWithOptions(decimal: true);
      case 'email':
        return TextInputType.emailAddress;
      case 'phone':
        return TextInputType.phone;
      case 'url':
        return TextInputType.url;
      case 'multiline':
        return TextInputType.multiline;
      case 'datetime':
        return TextInputType.datetime;
      case 'name':
        return TextInputType.name;
      case 'streetAddress':
        return TextInputType.streetAddress;
      case 'visiblePassword':
        return TextInputType.visiblePassword;
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final value = n.s('value', '') ?? '';
    if (value != _ctl.text) {
      _ctl.value = TextEditingValue(text: value, selection: TextSelection.collapsed(offset: value.length));
    }
    final radius = parseRadius(n['border_radius']);
    final borderColor = parseColor(n['border_color'], theme);
    final focusedColor = parseColor(n['focused_border_color'], theme);
    InputBorder? border;
    InputBorder? enabled;
    InputBorder? focused;
    if (n['border'] == 'none') {
      border = InputBorder.none;
    } else if (n['border'] == 'underline') {
      border = const UnderlineInputBorder();
    } else if (radius != null || borderColor != null || focusedColor != null || n['border_width'] != null) {
      final r = radius ?? BorderRadius.circular(4);
      final w = n.d('border_width');
      final side = w == 0 ? BorderSide.none : BorderSide(color: borderColor ?? const Color(0xFF000000), width: w ?? 1.0);
      final fside = w == 0
          ? BorderSide.none
          : BorderSide(color: focusedColor ?? borderColor ?? theme.colorScheme.primary, width: n.d('focused_border_width') ?? w ?? 2.0);
      border = OutlineInputBorder(borderRadius: r, borderSide: side);
      enabled = border;
      focused = OutlineInputBorder(borderRadius: r, borderSide: fside);
    }
    final password = n.b('password');
    final multiline = n.b('multiline');
    final prefixIcon = parseIcon(n['prefix_icon']);
    final suffixIcon = parseIcon(n['suffix_icon']);
    return TextField(
      controller: _ctl,
      focusNode: _focus,
      enabled: !n.disabled,
      obscureText: password && !_reveal,
      keyboardType: multiline ? TextInputType.multiline : _keyboard(),
      maxLines: multiline ? n.i('max_lines') : 1,
      minLines: multiline ? n.i('min_lines') : null,
      readOnly: n.b('read_only'),
      onTap: n.has('click') ? () => n.fire('click') : null,
      autocorrect: n.b('autocorrect', true),
      textAlign: parseTextAlign(n['text_align']),
      style: parseTextStyle(n['text_style'], theme)?.copyWith(fontSize: n.d('text_size')) ??
          (n.d('text_size') != null ? TextStyle(fontSize: n.d('text_size')) : null),
      cursorColor: parseColor(n['cursor_color'], theme),
      decoration: InputDecoration(
        labelText: n.s('label'),
        hintText: n.s('hint_text'),
        helperText: n['helper'] is String ? n.s('helper') : n.s('helper_text'),
        errorText: _error(),
        prefixIcon: prefixIcon != null ? Icon(prefixIcon) : null,
        prefix: childOf(n, 'prefix'),
        suffixIcon: password && n.b('can_reveal_password')
            ? IconButton(
                icon: Icon(_reveal ? Icons.visibility_off : Icons.visibility),
                onPressed: () => setState(() => _reveal = !_reveal))
            : suffixIcon != null
                ? Icon(suffixIcon)
                : null,
        suffix: childOf(n, 'suffix'),
        prefixText: n['prefix'] is String ? n.s('prefix') : n.s('prefix_text'),
        suffixText: n['suffix'] is String ? n.s('suffix') : n.s('suffix_text'),
        filled: n['filled'] is bool ? n['filled'] : null,
        fillColor: parseColor(n['fill_color'] ?? n['bgcolor'], theme),
        contentPadding: parseInsets(n['content_padding']),
        isDense: n['dense'] is bool ? n['dense'] : null,
        border: border,
        enabledBorder: enabled,
        focusedBorder: focused,
        counterText: n.s('counter_text'),
        hintStyle: parseTextStyle(n['hint_style'], theme),
        labelStyle: parseTextStyle(n['label_style'], theme),
      ),
      onChanged: (v) {
        n.props['value'] = v;
        n.fire('change', {'value': v});     // Python reads field.value, with or without a handler
      },
      onSubmitted: (v) {
        n.props['value'] = v;
        if (n.has('submit')) n.fire('submit', {'value': v});
      },
    );
  }
}

class CheckboxNode extends StatelessWidget {
  final Node n;
  const CheckboxNode(this.n, {super.key});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final cb = Checkbox(
      value: n['value'] is bool ? n['value'] : (n.b('tristate') ? null : false),
      tristate: n.b('tristate'),
      activeColor: parseColor(n['active_color'] ?? n['fill_color'], theme),
      checkColor: parseColor(n['check_color'], theme),
      shape: parseShape(n['shape'], theme),
      onChanged: n.disabled
          ? null
          : (v) {
              n.props['value'] = v;
              n.changed({'value'});
              n.fire('change', {'value': v});
            },
    );
    final label = n.s('label');
    if (label == null) return cb;
    return InkWell(
      onTap: n.disabled
          ? null
          : () {
              final v = !(n.b('value'));
              n.props['value'] = v;
              n.changed({'value'});
              n.fire('change', {'value': v});
            },
      child: Row(mainAxisSize: MainAxisSize.min, children: [cb, Flexible(child: Text(label))]),
    );
  }
}

class DropdownNode extends StatelessWidget {
  final Node n;
  const DropdownNode(this.n, {super.key});

  @override
  Widget build(BuildContext context) {
    final opts = (n['options'] as List? ?? const []).whereType<Map>().toList();
    final value = n.s('value');
    final keys = [for (final o in opts) (o['key'] ?? o['text'])?.toString()];
    return DropdownMenu<String>(
      initialSelection: keys.contains(value) ? value : null,
      label: n.s('label') != null ? Text(n.s('label')!) : null,
      hintText: n.s('hint_text'),
      errorText: n.s('error_text') ?? n.s('error'),
      helperText: n.s('helper_text') ?? n.s('helper'),
      enabled: !n.disabled,
      expandedInsets: n['expand'] != null ? EdgeInsets.zero : null,
      width: n.d('width'),
      dropdownMenuEntries: [
        for (var i = 0; i < opts.length; i++)
          DropdownMenuEntry(value: keys[i] ?? '$i', label: (opts[i]['text'] ?? opts[i]['key'] ?? '').toString()),
      ],
      onSelected: (v) {
        n.props['value'] = v;
        n.fire('select', {'value': v});
        n.fire('change', {'value': v});
      },
    );
  }
}

class PageViewNode extends StatefulWidget {
  final Node node;
  const PageViewNode(this.node, {super.key});

  @override
  State<PageViewNode> createState() => _PageViewNodeState();
}

class _PageViewNodeState extends State<PageViewNode> {
  late PageController _ctl;
  Node get n => widget.node;

  @override
  void initState() {
    super.initState();
    _ctl = PageController(initialPage: n.i('selected_index', 0)!, viewportFraction: n.d('viewport_fraction', 1)!);
    n.addMethodHandler(_method);
  }

  Future<dynamic> _method(String name, Map<String, dynamic> args) async {
    if (name == 'go_to_page' && _ctl.hasClients) {
      final ms = toD(args['duration'], 300)!;
      await _ctl.animateToPage((args['index'] as num).toInt(),
          duration: Duration(milliseconds: ms.round()), curve: parseCurve(args['curve'], Curves.ease));
    }
  }

  @override
  void dispose() {
    n.removeMethodHandler(_method);
    _ctl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return PageView(
      controller: _ctl,
      padEnds: n.b('pad_ends', true),
      scrollDirection: n['horizontal'] == false ? Axis.vertical : Axis.horizontal,
      onPageChanged: (i) {
        n.props['selected_index'] = i;
        if (n.has('change')) n.fire('change', i.toString());
      },
      children: childrenOf(n, 'controls'),
    );
  }
}

ButtonStyle? buttonStyleOf(dynamic v, ThemeData theme) => parseButtonStyle(v, theme);
