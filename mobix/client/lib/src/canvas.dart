// The canvas control: shapes from Python painted with Flutter's Canvas.

import 'dart:async';
import 'dart:ui' as ui;

import 'package:material_ui/material_ui.dart';

import 'node.dart';
import 'parse.dart';

class CanvasNode extends StatefulWidget {
  final Node node;
  const CanvasNode(this.node, {super.key});

  @override
  State<CanvasNode> createState() => _CanvasNodeState();
}

class _CanvasNodeState extends State<CanvasNode> {
  Size _last = Size.zero;
  Timer? _timer;

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  void _resized(Size size) {
    if (!widget.node.has('resize') || size == _last) return;
    _last = size;
    _timer?.cancel();
    final wait = widget.node.i('resize_interval', 10)!;
    _timer = Timer(Duration(milliseconds: _first ? 0 : wait), () {
      widget.node.fire('resize', {'width': size.width, 'height': size.height});
    });
    _first = false;
  }

  bool _first = true;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final shapes = (widget.node['shapes'] as List? ?? const []);
    return LayoutBuilder(builder: (context, c) {
      final size = Size(c.hasBoundedWidth ? c.maxWidth : (widget.node.d('width') ?? 0),
          c.hasBoundedHeight ? c.maxHeight : (widget.node.d('height') ?? 0));
      WidgetsBinding.instance.addPostFrameCallback((_) => _resized(size));
      return CustomPaint(size: size, painter: _Painter(shapes, theme));
    });
  }
}

class _Painter extends CustomPainter {
  final List shapes;
  final ThemeData theme;
  _Painter(this.shapes, this.theme);

  @override
  bool shouldRepaint(_Painter old) => !identical(old.shapes, shapes) || old.theme != theme;

  Paint _paint(dynamic p) {
    final paint = Paint()..isAntiAlias = true;
    if (p is! Map) {
      paint.color = theme.colorScheme.onSurface;
      return paint;
    }
    paint.color = parseColor(p['color'], theme, theme.colorScheme.onSurface)!;
    paint.isAntiAlias = p['anti_alias'] != false;
    if (p['stroke_width'] is num) paint.strokeWidth = (p['stroke_width'] as num).toDouble();
    paint.style = p['style'] == 'stroke' ? PaintingStyle.stroke : PaintingStyle.fill;
    paint.strokeCap = p['stroke_cap'] == 'round'
        ? StrokeCap.round
        : p['stroke_cap'] == 'square'
            ? StrokeCap.square
            : StrokeCap.butt;
    paint.strokeJoin = p['stroke_join'] == 'round'
        ? StrokeJoin.round
        : p['stroke_join'] == 'bevel'
            ? StrokeJoin.bevel
            : StrokeJoin.miter;
    final g = p['gradient'];
    if (g is Map) {
      final colors = [for (final c in (g['colors'] as List? ?? const [])) parseColor(c, theme, Colors.transparent)!];
      final stops = (g['color_stops'] as List?)?.map((e) => toD(e, 0)!).toList();
      if (g['_'] == 'radial') {
        paint.shader = ui.Gradient.radial(
            parseOffset(g['center']) ?? Offset.zero, toD(g['radius'], 1)!, colors, stops);
      } else {
        paint.shader = ui.Gradient.linear(
            parseOffset(g['begin']) ?? Offset.zero, parseOffset(g['end']) ?? Offset.zero, colors, stops);
      }
    }
    final blur = toD(p['blur_image']);
    if (blur != null) paint.maskFilter = MaskFilter.blur(BlurStyle.normal, blur);
    return paint;
  }

  Path _dash(Path source, List dash) {
    final pattern = dash.map((e) => toD(e, 1)!).toList();
    if (pattern.isEmpty) return source;
    final out = Path();
    for (final m in source.computeMetrics()) {
      var dist = 0.0;
      var i = 0;
      var draw = true;
      while (dist < m.length) {
        final len = pattern[i % pattern.length];
        if (draw) out.addPath(m.extractPath(dist, dist + len), Offset.zero);
        dist += len;
        draw = !draw;
        i++;
      }
    }
    return out;
  }

  void _drawPath(Canvas canvas, Path path, Paint paint, dynamic p) {
    final dash = p is Map ? p['stroke_dash_pattern'] : null;
    canvas.drawPath(dash is List && dash.isNotEmpty ? _dash(path, dash) : path, paint);
  }

  Path _buildPath(List elements) {
    final path = Path();
    for (final e in elements) {
      if (e is! Map) continue;
      double v(String k) => toD(e[k], 0)!;
      switch (e['_']) {
        case 'moveto':
          path.moveTo(v('x'), v('y'));
          break;
        case 'lineto':
          path.lineTo(v('x'), v('y'));
          break;
        case 'cubicto':
          path.cubicTo(v('cp1x'), v('cp1y'), v('cp2x'), v('cp2y'), v('x'), v('y'));
          break;
        case 'conicto':
          path.conicTo(v('cp1x'), v('cp1y'), v('x'), v('y'), toD(e['w'], 1)!);
          break;
        case 'arc':
          path.addArc(Rect.fromLTWH(v('x'), v('y'), v('width'), v('height')), v('start_angle'), v('sweep_angle'));
          break;
        case 'arcto':
          path.arcToPoint(Offset(v('x'), v('y')),
              radius: Radius.circular(v('radius')),
              rotation: v('rotation'),
              largeArc: e['large_arc'] == true,
              clockwise: e['clockwise'] != false);
          break;
        case 'oval':
          path.addOval(Rect.fromLTWH(v('x'), v('y'), v('width'), v('height')));
          break;
        case 'rect':
          final r = parseRadius(e['border_radius']);
          final rect = Rect.fromLTWH(v('x'), v('y'), v('width'), v('height'));
          r != null ? path.addRRect(r.toRRect(rect)) : path.addRect(rect);
          break;
        case 'subpath':
          path.addPath(_buildPath(e['elements'] as List? ?? const []), Offset(v('x'), v('y')));
          break;
        case 'close':
          path.close();
          break;
      }
    }
    return path;
  }

  @override
  void paint(Canvas canvas, Size size) {
    for (final s in shapes) {
      if (s is! Map) continue;
      double v(String k) => toD(s[k], 0)!;
      final p = s['paint'];
      switch (s['_']) {
        case 'line':
          final paint = _paint(p)..style = PaintingStyle.stroke;
          final path = Path()
            ..moveTo(v('x1'), v('y1'))
            ..lineTo(v('x2'), v('y2'));
          _drawPath(canvas, path, paint, p);
          break;
        case 'circle':
          canvas.drawCircle(Offset(v('x'), v('y')), v('radius'), _paint(p));
          break;
        case 'oval':
          canvas.drawOval(Rect.fromLTWH(v('x'), v('y'), v('width'), v('height')), _paint(p));
          break;
        case 'arc':
          canvas.drawArc(Rect.fromLTWH(v('x'), v('y'), v('width'), v('height')), v('start_angle'), v('sweep_angle'),
              s['use_center'] == true, _paint(p));
          break;
        case 'rect':
          final rect = Rect.fromLTWH(v('x'), v('y'), v('width'), v('height'));
          final r = parseRadius(s['border_radius']);
          r != null ? canvas.drawRRect(r.toRRect(rect), _paint(p)) : canvas.drawRect(rect, _paint(p));
          break;
        case 'path':
          _drawPath(canvas, _buildPath(s['elements'] as List? ?? const []), _paint(p), p);
          break;
        case 'fill':
          canvas.drawPaint(_paint(p));
          break;
        case 'color':
          canvas.drawColor(parseColor(s['color'], theme, Colors.transparent)!, BlendMode.srcOver);
          break;
        case 'points':
          final pts = [for (final q in (s['points'] as List? ?? const [])) parseOffset(q) ?? Offset.zero];
          canvas.drawPoints(
              s['point_mode'] == 'lines'
                  ? ui.PointMode.lines
                  : s['point_mode'] == 'polygon'
                      ? ui.PointMode.polygon
                      : ui.PointMode.points,
              pts,
              _paint(p));
          break;
        case 'text':
          final style = parseTextStyle(s['style'], theme) ?? const TextStyle();
          final tp = TextPainter(
            text: TextSpan(text: s['value']?.toString() ?? '', style: style.copyWith(color: style.color ?? theme.colorScheme.onSurface)),
            textAlign: parseTextAlign(s['text_align']),
            textDirection: TextDirection.ltr,
            maxLines: s['max_lines'] is num ? (s['max_lines'] as num).toInt() : null,
            ellipsis: s['ellipsis']?.toString(),
          )..layout(maxWidth: toD(s['max_width'], double.infinity)!);
          final a = parseAlignment(s['alignment'], Alignment.topLeft)!;
          final dx = v('x') - (a.x + 1) / 2 * tp.width;
          final dy = v('y') - (a.y + 1) / 2 * tp.height;
          final rot = toD(s['rotate'], 0)!;
          if (rot != 0) {
            canvas.save();
            canvas.translate(v('x'), v('y'));
            canvas.rotate(rot);
            canvas.translate(-v('x'), -v('y'));
            tp.paint(canvas, Offset(dx, dy));
            canvas.restore();
          } else {
            tp.paint(canvas, Offset(dx, dy));
          }
          break;
      }
    }
  }
}
