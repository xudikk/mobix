// Turning property values from Python into Flutter objects.

import 'dart:io';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:material_ui/material_ui.dart';

import 'icons.g.dart';
import 'remote_assets.dart';

// ------------------------------------------------------------------ numbers
double? toD(dynamic v, [double? fallback]) => v is num ? v.toDouble() : fallback;

// ------------------------------------------------------------------ colours
Color? _scheme(ColorScheme s, String n) {
  switch (n) {
    case 'primary':
      return s.primary;
    case 'onprimary':
      return s.onPrimary;
    case 'primarycontainer':
      return s.primaryContainer;
    case 'onprimarycontainer':
      return s.onPrimaryContainer;
    case 'secondary':
      return s.secondary;
    case 'onsecondary':
      return s.onSecondary;
    case 'secondarycontainer':
      return s.secondaryContainer;
    case 'onsecondarycontainer':
      return s.onSecondaryContainer;
    case 'tertiary':
      return s.tertiary;
    case 'ontertiary':
      return s.onTertiary;
    case 'tertiarycontainer':
      return s.tertiaryContainer;
    case 'ontertiarycontainer':
      return s.onTertiaryContainer;
    case 'error':
      return s.error;
    case 'onerror':
      return s.onError;
    case 'errorcontainer':
      return s.errorContainer;
    case 'onerrorcontainer':
      return s.onErrorContainer;
    case 'surface':
      return s.surface;
    case 'onsurface':
      return s.onSurface;
    case 'onsurfacevariant':
      return s.onSurfaceVariant;
    case 'surfacebright':
      return s.surfaceBright;
    case 'surfacedim':
      return s.surfaceDim;
    case 'surfacecontainer':
      return s.surfaceContainer;
    case 'surfacecontainerlow':
      return s.surfaceContainerLow;
    case 'surfacecontainerlowest':
      return s.surfaceContainerLowest;
    case 'surfacecontainerhigh':
      return s.surfaceContainerHigh;
    case 'surfacecontainerhighest':
      return s.surfaceContainerHighest;
    case 'outline':
      return s.outline;
    case 'outlinevariant':
      return s.outlineVariant;
    case 'shadow':
      return s.shadow;
    case 'scrim':
      return s.scrim;
    case 'surfacetint':
      return s.surfaceTint;
    case 'inversesurface':
      return s.inverseSurface;
    case 'oninversesurface':
      return s.onInverseSurface;
    case 'inverseprimary':
      return s.inversePrimary;
  }
  return null;
}

const Map<String, Color> _plain = {
  'white10': Colors.white10,
  'white12': Colors.white12,
  'white24': Colors.white24,
  'white30': Colors.white30,
  'white38': Colors.white38,
  'white54': Colors.white54,
  'white60': Colors.white60,
  'white70': Colors.white70,
  'white': Colors.white,
  'black12': Colors.black12,
  'black26': Colors.black26,
  'black38': Colors.black38,
  'black45': Colors.black45,
  'black54': Colors.black54,
  'black87': Colors.black87,
  'black': Colors.black,
  'transparent': Colors.transparent,
};

const Map<String, MaterialColor> _material = {
  'red': Colors.red,
  'pink': Colors.pink,
  'purple': Colors.purple,
  'deeppurple': Colors.deepPurple,
  'indigo': Colors.indigo,
  'blue': Colors.blue,
  'lightblue': Colors.lightBlue,
  'cyan': Colors.cyan,
  'teal': Colors.teal,
  'green': Colors.green,
  'lightgreen': Colors.lightGreen,
  'lime': Colors.lime,
  'yellow': Colors.yellow,
  'amber': Colors.amber,
  'orange': Colors.orange,
  'deeporange': Colors.deepOrange,
  'brown': Colors.brown,
  'bluegrey': Colors.blueGrey,
  'grey': Colors.grey,
};

const Map<String, MaterialAccentColor> _accents = {
  'redaccent': Colors.redAccent,
  'pinkaccent': Colors.pinkAccent,
  'purpleaccent': Colors.purpleAccent,
  'deeppurpleaccent': Colors.deepPurpleAccent,
  'indigoaccent': Colors.indigoAccent,
  'blueaccent': Colors.blueAccent,
  'lightblueaccent': Colors.lightBlueAccent,
  'cyanaccent': Colors.cyanAccent,
  'tealaccent': Colors.tealAccent,
  'greenaccent': Colors.greenAccent,
  'lightgreenaccent': Colors.lightGreenAccent,
  'limeaccent': Colors.limeAccent,
  'yellowaccent': Colors.yellowAccent,
  'amberaccent': Colors.amberAccent,
  'orangeaccent': Colors.orangeAccent,
  'deeporangeaccent': Colors.deepOrangeAccent,
};

final _named = RegExp(r'^([a-zA-Z]+)([0-9]*)$');

Color? _hex(String h) {
  if (h.length == 3 || h.length == 4) h = h.split('').map((c) => c + c).join();
  if (h.length == 6) h = 'ff$h';
  if (h.length != 8) return null;
  final v = int.tryParse(h, radix: 16);
  return v == null ? null : Color(v);
}

Color? parseColor(dynamic value, ThemeData? theme, [Color? fallback]) {
  if (value is! String || value.isEmpty) return fallback;
  final parts = value.split(',');
  final c = parts[0].trim();
  Color? color;
  if (c.startsWith('#')) {
    color = _hex(c.substring(1));
  } else if (c.startsWith('0x')) {
    color = _hex(c.substring(2));
  } else {
    final m = _named.firstMatch(c);
    if (m != null) {
      final name = m.group(1)!.toLowerCase();
      final shade = int.tryParse(m.group(2) ?? '') ?? 0;
      if (theme != null) color = _scheme(theme.colorScheme, name);
      color ??= _plain[c.toLowerCase()];
      color ??= _material[name] != null ? (_material[name]![shade] ?? _material[name]) : null;
      color ??= _accents[name] != null ? (_accents[name]![shade] ?? _accents[name]) : null;
    }
  }
  if (color != null && parts.length > 1) {
    color = color.withValues(alpha: double.tryParse(parts[1].trim()) ?? 1);
  }
  return color ?? fallback;
}

// ------------------------------------------------------------------ geometry
EdgeInsets? parseInsets(dynamic v, [EdgeInsets? fallback]) {
  if (v is num) return EdgeInsets.all(v.toDouble());
  if (v is List && v.length == 4) {
    return EdgeInsets.fromLTRB(toD(v[0], 0)!, toD(v[1], 0)!, toD(v[2], 0)!, toD(v[3], 0)!);
  }
  return fallback;
}

BorderRadius? parseRadius(dynamic v, [BorderRadius? fallback]) {
  if (v is num) return BorderRadius.circular(v.toDouble());
  if (v is List && v.length == 4) {
    return BorderRadius.only(
      topLeft: Radius.circular(toD(v[0], 0)!),
      topRight: Radius.circular(toD(v[1], 0)!),
      bottomLeft: Radius.circular(toD(v[2], 0)!),
      bottomRight: Radius.circular(toD(v[3], 0)!),
    );
  }
  return fallback;
}

Alignment? parseAlignment(dynamic v, [Alignment? fallback]) {
  if (v is List && v.length == 2) return Alignment(toD(v[0], 0)!, toD(v[1], 0)!);
  return fallback;
}

Offset? parseOffset(dynamic v) {
  if (v is List && v.length >= 2) return Offset(toD(v[0], 0)!, toD(v[1], 0)!);
  if (v is Map) return Offset(toD(v['x'], 0)!, toD(v['y'], 0)!);
  return null;
}

BorderSide parseSide(dynamic v, ThemeData theme, [Color defaultColor = Colors.black]) {
  if (v is! Map) return BorderSide.none;
  final w = toD(v['width'], 1)!;
  if (w == 0) return BorderSide.none;
  return BorderSide(
    width: w,
    color: parseColor(v['color'], theme, defaultColor)!,
    strokeAlign: toD(v['stroke_align'], BorderSide.strokeAlignInside)!,
    style: w == 0 ? BorderStyle.none : BorderStyle.solid,
  );
}

Border? parseBorder(dynamic v, ThemeData theme) {
  if (v is! Map) return null;
  return Border(
    top: parseSide(v['top'], theme),
    right: parseSide(v['right'], theme),
    bottom: parseSide(v['bottom'], theme),
    left: parseSide(v['left'], theme),
  );
}

OutlinedBorder? parseShape(dynamic v, ThemeData theme) {
  if (v is! Map) return null;
  final side = v['side'] is Map ? parseSide(v['side'], theme) : BorderSide.none;
  switch (v['_']) {
    case 'stadium':
      return StadiumBorder(side: side);
    case 'circle':
      return CircleBorder(side: side);
    case 'beveled':
      return BeveledRectangleBorder(side: side, borderRadius: parseRadius(v['radius'], BorderRadius.zero)!);
    case 'continuous':
      return ContinuousRectangleBorder(side: side, borderRadius: parseRadius(v['radius'], BorderRadius.zero)!);
    default:
      return RoundedRectangleBorder(side: side, borderRadius: parseRadius(v['radius'], BorderRadius.zero)!);
  }
}

List<BoxShadow>? parseShadows(dynamic v, ThemeData theme) {
  if (v == null) return null;
  final list = v is List ? v : [v];
  return [
    for (final s in list)
      if (s is Map)
        BoxShadow(
          color: parseColor(s['color'], theme, Colors.black)!,
          offset: parseOffset(s['offset']) ?? Offset.zero,
          blurRadius: toD(s['blur_radius'], 0)!,
          spreadRadius: toD(s['spread_radius'], 0)!,
          blurStyle: s['blur_style'] == 'inner'
              ? BlurStyle.inner
              : s['blur_style'] == 'outer'
                  ? BlurStyle.outer
                  : s['blur_style'] == 'solid'
                      ? BlurStyle.solid
                      : BlurStyle.normal,
        ),
  ];
}

TileMode _tile(dynamic v) {
  switch (v) {
    case 'mirror':
      return TileMode.mirror;
    case 'repeated':
      return TileMode.repeated;
    case 'decal':
      return TileMode.decal;
  }
  return TileMode.clamp;
}

Gradient? parseGradient(dynamic v, ThemeData theme) {
  if (v is! Map) return null;
  final colors = [for (final c in (v['colors'] as List? ?? const [])) parseColor(c, theme, Colors.transparent)!];
  if (colors.length < 2) return null;
  final stops = (v['stops'] as List?)?.map((e) => toD(e, 0)!).toList();
  final rotation = toD(v['rotation']);
  final transform = rotation != null ? GradientRotation(rotation) : null;
  switch (v['_']) {
    case 'radial':
      return RadialGradient(
          colors: colors,
          stops: stops,
          center: parseAlignment(v['center'], Alignment.center)!,
          radius: toD(v['radius'], 0.5)!,
          focal: parseAlignment(v['focal']),
          focalRadius: toD(v['focal_radius'], 0)!,
          tileMode: _tile(v['tile_mode']),
          transform: transform);
    case 'sweep':
      return SweepGradient(
          colors: colors,
          stops: stops,
          center: parseAlignment(v['center'], Alignment.center)!,
          startAngle: toD(v['start_angle'], 0)!,
          endAngle: toD(v['end_angle'], math.pi * 2)!,
          tileMode: _tile(v['tile_mode']),
          transform: transform);
    default:
      return LinearGradient(
          colors: colors,
          stops: stops,
          begin: parseAlignment(v['begin'], Alignment.centerLeft)!,
          end: parseAlignment(v['end'], Alignment.centerRight)!,
          tileMode: _tile(v['tile_mode']),
          transform: transform);
  }
}

// ------------------------------------------------------------------ pictures
String assetsDir = '';

ImageProvider? imageProvider(String? src) {
  if (src == null || src.isEmpty) return null;
  if (src.startsWith('http://') || src.startsWith('https://')) {
    // In a browser a site may forbid reading its pictures (CORS): then the browser shows them itself.
    return NetworkImage(src, webHtmlElementStrategy: WebHtmlElementStrategy.fallback);
  }
  if (remoteAssets != null) return RemoteAssetImage(src); // Mobix Preview: the file is on the computer
  var path = src;
  if (!File(path).isAbsolute) path = '$assetsDir/${src.startsWith('/') ? src.substring(1) : src}';
  return FileImage(File(path));
}

BoxFit? parseFit(dynamic v) {
  switch (v) {
    case 'cover':
      return BoxFit.cover;
    case 'contain':
      return BoxFit.contain;
    case 'fill':
      return BoxFit.fill;
    case 'fitWidth':
      return BoxFit.fitWidth;
    case 'fitHeight':
      return BoxFit.fitHeight;
    case 'none':
      return BoxFit.none;
    case 'scaleDown':
      return BoxFit.scaleDown;
  }
  return null;
}

DecorationImage? parseDecorationImage(dynamic v) {
  if (v is! Map) return null;
  final p = imageProvider(v['src']?.toString());
  if (p == null) return null;
  return DecorationImage(
    image: p,
    fit: parseFit(v['fit']),
    alignment: parseAlignment(v['alignment'], Alignment.center)!,
    opacity: toD(v['opacity'], 1)!,
  );
}

BoxDecoration? parseBoxDecoration(dynamic v, ThemeData theme) {
  if (v is! Map) return null;
  return BoxDecoration(
    color: parseColor(v['bgcolor'], theme),
    gradient: parseGradient(v['gradient'], theme),
    border: parseBorder(v['border'], theme),
    borderRadius: parseRadius(v['border_radius']),
    boxShadow: parseShadows(v['shadows'], theme),
    image: parseDecorationImage(v['image']),
    shape: v['shape'] == 'circle' ? BoxShape.circle : BoxShape.rectangle,
  );
}

// ------------------------------------------------------------------ text
FontWeight? parseWeight(dynamic v) {
  switch (v) {
    case 'normal':
    case 'w400':
      return FontWeight.w400;
    case 'bold':
    case 'w700':
      return FontWeight.w700;
    case 'w100':
      return FontWeight.w100;
    case 'w200':
      return FontWeight.w200;
    case 'w300':
      return FontWeight.w300;
    case 'w500':
      return FontWeight.w500;
    case 'w600':
      return FontWeight.w600;
    case 'w800':
      return FontWeight.w800;
    case 'w900':
      return FontWeight.w900;
  }
  return null;
}

List<FontVariation>? weightVariation(dynamic v) {
  final w = parseWeight(v);
  return w == null ? null : [FontVariation('wght', w.value.toDouble())];
}

TextDecoration? _decoration(dynamic v) {
  if (v is! num) return null;
  final n = v.toInt();
  return TextDecoration.combine([
    if (n & 1 != 0) TextDecoration.underline,
    if (n & 2 != 0) TextDecoration.overline,
    if (n & 4 != 0) TextDecoration.lineThrough,
  ]);
}

TextOverflow? parseOverflow(dynamic v) {
  switch (v) {
    case 'ellipsis':
      return TextOverflow.ellipsis;
    case 'clip':
      return TextOverflow.clip;
    case 'fade':
      return TextOverflow.fade;
    case 'visible':
      return TextOverflow.visible;
  }
  return null;
}

TextStyle? parseTextStyle(dynamic v, ThemeData theme) {
  if (v is! Map) return null;
  return TextStyle(
    fontSize: toD(v['size']),
    height: toD(v['height']),
    fontWeight: parseWeight(v['weight']),
    fontVariations: weightVariation(v['weight']),
    fontStyle: v['italic'] == true ? FontStyle.italic : null,
    decoration: _decoration(v['decoration']),
    decorationColor: parseColor(v['decoration_color'], theme),
    decorationThickness: toD(v['decoration_thickness']),
    fontFamily: v['font_family']?.toString(),
    color: parseColor(v['color'], theme),
    backgroundColor: parseColor(v['bgcolor'], theme),
    letterSpacing: toD(v['letter_spacing']),
    wordSpacing: toD(v['word_spacing']),
    overflow: parseOverflow(v['overflow']),
  );
}

TextAlign parseTextAlign(dynamic v, [TextAlign fallback = TextAlign.start]) {
  switch (v) {
    case 'left':
      return TextAlign.left;
    case 'right':
      return TextAlign.right;
    case 'center':
      return TextAlign.center;
    case 'justify':
      return TextAlign.justify;
    case 'end':
      return TextAlign.end;
    case 'start':
      return TextAlign.start;
  }
  return fallback;
}

TextStyle? themeTextStyle(dynamic v, ThemeData theme) {
  final t = theme.textTheme;
  switch (v) {
    case 'displayLarge':
      return t.displayLarge;
    case 'displayMedium':
      return t.displayMedium;
    case 'displaySmall':
      return t.displaySmall;
    case 'headlineLarge':
      return t.headlineLarge;
    case 'headlineMedium':
      return t.headlineMedium;
    case 'headlineSmall':
      return t.headlineSmall;
    case 'titleLarge':
      return t.titleLarge;
    case 'titleMedium':
      return t.titleMedium;
    case 'titleSmall':
      return t.titleSmall;
    case 'labelLarge':
      return t.labelLarge;
    case 'labelMedium':
      return t.labelMedium;
    case 'labelSmall':
      return t.labelSmall;
    case 'bodyLarge':
      return t.bodyLarge;
    case 'bodyMedium':
      return t.bodyMedium;
    case 'bodySmall':
      return t.bodySmall;
  }
  return null;
}

// ------------------------------------------------------------------ layout enums
MainAxisAlignment parseMainAxis(dynamic v, [MainAxisAlignment f = MainAxisAlignment.start]) {
  switch (v) {
    case 'start':
      return MainAxisAlignment.start;
    case 'end':
      return MainAxisAlignment.end;
    case 'center':
      return MainAxisAlignment.center;
    case 'spaceBetween':
      return MainAxisAlignment.spaceBetween;
    case 'spaceAround':
      return MainAxisAlignment.spaceAround;
    case 'spaceEvenly':
      return MainAxisAlignment.spaceEvenly;
  }
  return f;
}

CrossAxisAlignment parseCrossAxis(dynamic v, [CrossAxisAlignment f = CrossAxisAlignment.start]) {
  switch (v) {
    case 'start':
      return CrossAxisAlignment.start;
    case 'end':
      return CrossAxisAlignment.end;
    case 'center':
      return CrossAxisAlignment.center;
    case 'stretch':
      return CrossAxisAlignment.stretch;
    case 'baseline':
      return CrossAxisAlignment.baseline;
  }
  return f;
}

Clip parseClip(dynamic v, Clip fallback) {
  switch (v) {
    case 'none':
      return Clip.none;
    case 'hardEdge':
      return Clip.hardEdge;
    case 'antiAlias':
      return Clip.antiAlias;
    case 'antiAliasWithSaveLayer':
      return Clip.antiAliasWithSaveLayer;
  }
  return fallback;
}

// ------------------------------------------------------------------ animation
Curve parseCurve(dynamic v, [Curve fallback = Curves.linear]) {
  switch (v) {
    case 'bounceIn':
      return Curves.bounceIn;
    case 'bounceInOut':
      return Curves.bounceInOut;
    case 'bounceOut':
      return Curves.bounceOut;
    case 'decelerate':
      return Curves.decelerate;
    case 'ease':
      return Curves.ease;
    case 'easeIn':
      return Curves.easeIn;
    case 'easeInBack':
      return Curves.easeInBack;
    case 'easeInCirc':
      return Curves.easeInCirc;
    case 'easeInCubic':
      return Curves.easeInCubic;
    case 'easeInExpo':
      return Curves.easeInExpo;
    case 'easeInOut':
      return Curves.easeInOut;
    case 'easeInOutBack':
      return Curves.easeInOutBack;
    case 'easeInOutCirc':
      return Curves.easeInOutCirc;
    case 'easeInOutCubic':
      return Curves.easeInOutCubic;
    case 'easeInOutCubicEmphasized':
      return Curves.easeInOutCubicEmphasized;
    case 'easeInOutExpo':
      return Curves.easeInOutExpo;
    case 'easeInOutQuad':
      return Curves.easeInOutQuad;
    case 'easeInOutQuart':
      return Curves.easeInOutQuart;
    case 'easeInOutQuint':
      return Curves.easeInOutQuint;
    case 'easeInOutSine':
      return Curves.easeInOutSine;
    case 'easeInQuad':
      return Curves.easeInQuad;
    case 'easeInQuart':
      return Curves.easeInQuart;
    case 'easeInQuint':
      return Curves.easeInQuint;
    case 'easeInSine':
      return Curves.easeInSine;
    case 'easeInToLinear':
      return Curves.easeInToLinear;
    case 'easeOut':
      return Curves.easeOut;
    case 'easeOutBack':
      return Curves.easeOutBack;
    case 'easeOutCirc':
      return Curves.easeOutCirc;
    case 'easeOutCubic':
      return Curves.easeOutCubic;
    case 'easeOutExpo':
      return Curves.easeOutExpo;
    case 'easeOutQuad':
      return Curves.easeOutQuad;
    case 'easeOutQuart':
      return Curves.easeOutQuart;
    case 'easeOutQuint':
      return Curves.easeOutQuint;
    case 'easeOutSine':
      return Curves.easeOutSine;
    case 'elasticIn':
      return Curves.elasticIn;
    case 'elasticInOut':
      return Curves.elasticInOut;
    case 'elasticOut':
      return Curves.elasticOut;
    case 'fastLinearToSlowEaseIn':
      return Curves.fastLinearToSlowEaseIn;
    case 'fastOutSlowIn':
      return Curves.fastOutSlowIn;
    case 'linearToEaseOut':
      return Curves.linearToEaseOut;
    case 'slowMiddle':
      return Curves.slowMiddle;
    case 'linear':
      return Curves.linear;
  }
  return fallback;
}

class Anim {
  final Duration duration;
  final Curve curve;
  const Anim(this.duration, this.curve);
}

/// `animate=True`, `animate=300` or `Animation(300, curve)` (sent as [ms, curve]).
Anim? parseAnim(dynamic v) {
  if (v == null || v == false) return null;
  if (v == true) return const Anim(Duration(milliseconds: 1000), Curves.linear);
  if (v is num) return Anim(Duration(milliseconds: v.toInt()), Curves.linear);
  if (v is List && v.isNotEmpty) {
    final ms = toD(v[0], 1000)!;
    return Anim(Duration(microseconds: (ms * 1000).round()), parseCurve(v.length > 1 ? v[1] : null));
  }
  return null;
}

// ------------------------------------------------------------------ icons
IconData? parseIcon(dynamic v) {
  if (v is! String) return null;
  final cp = materialIcons[v];
  if (cp == null) return null;
  // ignore: non_const_argument_for_const_parameter
  return IconData(cp.abs(), fontFamily: 'MaterialIcons', matchTextDirection: cp < 0);
}

ui.ImageFilter? parseBlur(dynamic v) {
  if (v == null) return null;
  if (v is num) return ui.ImageFilter.blur(sigmaX: v.toDouble(), sigmaY: v.toDouble());
  if (v is List && v.length >= 2) return ui.ImageFilter.blur(sigmaX: toD(v[0], 0)!, sigmaY: toD(v[1], 0)!);
  if (v is Map) {
    return ui.ImageFilter.blur(
        sigmaX: toD(v['sigma_x'], 0)!, sigmaY: toD(v['sigma_y'], 0)!, tileMode: _tile(v['tile_mode']));
  }
  return null;
}
