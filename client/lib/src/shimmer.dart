// A shimmering placeholder: a light band moves across the child's shape.

import 'package:material_ui/material_ui.dart';

class Shimmer extends StatefulWidget {
  final Widget child;
  final Color baseColor;
  final Color highlightColor;
  final Duration period;

  const Shimmer(
      {super.key,
      required this.child,
      required this.baseColor,
      required this.highlightColor,
      this.period = const Duration(milliseconds: 1500)});

  @override
  State<Shimmer> createState() => _ShimmerState();
}

class _ShimmerState extends State<Shimmer> with SingleTickerProviderStateMixin {
  late final AnimationController _ctl = AnimationController(vsync: this, duration: widget.period)..repeat();

  @override
  void dispose() {
    _ctl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _ctl,
      child: widget.child,
      builder: (context, child) {
        final t = _ctl.value;
        return ShaderMask(
          blendMode: BlendMode.srcATop,
          shaderCallback: (rect) => LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.centerRight,
            colors: [widget.baseColor, widget.baseColor, widget.highlightColor, widget.baseColor, widget.baseColor],
            stops: const [0.0, 0.35, 0.5, 0.65, 1.0],
            transform: _Slide(t),
          ).createShader(rect),
          child: child,
        );
      },
    );
  }
}

class _Slide extends GradientTransform {
  final double t;
  const _Slide(this.t);

  @override
  Matrix4? transform(Rect bounds, {TextDirection? textDirection}) =>
      Matrix4.translationValues(bounds.width * (t * 2 - 1), 0, 0);
}
