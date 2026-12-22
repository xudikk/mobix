// Radio groups, badges, drawers, tabs, rich text, date and time pickers, bottom sheets, and the phone's
// own actions (open a link, share, copy, vibrate).

import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'browser.dart';
import 'build.dart';
import 'node.dart';
import 'os.dart';
import 'parse.dart';

// ------------------------------------------------------------------ radio, badge, drawer
class RadioGroupNode extends StatelessWidget {
  final Node n;
  const RadioGroupNode(this.n, {super.key});

  @override
  Widget build(BuildContext context) => RadioGroup<String>(
        groupValue: n.s('value'),
        onChanged: (v) {
          if (n.disabled) return;
          n.props['value'] = v;
          n.fire('change', {'value': v});
          n.changed({'value'});
        },
        child: childOf(n, 'content') ?? const SizedBox.shrink(),
      );
}

Widget radio(Node n, ThemeData theme) {
  final value = n.s('value', '')!;
  final dot = Radio<String>(value: value, enabled: !n.disabled, activeColor: parseColor(n['active_color'], theme));
  final label = n.s('label');
  if (label == null) return dot;
  return Builder(
    builder: (context) => InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: n.disabled ? null : () => RadioGroup.maybeOf<String>(context)?.onChanged(value),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        dot,
        Flexible(child: Padding(padding: const EdgeInsets.only(right: 12), child: Text(label))),
      ]),
    ),
  );
}

Widget badge(Node n, ThemeData theme) {
  final text = n['label'] ?? n['text'];
  final it = Badge(
    label: n.child('label') != null ? childOf(n, 'label') : (text == null ? null : Text(text.toString())),
    isLabelVisible: n.b('label_visible', true),
    backgroundColor: parseColor(n['bgcolor'], theme),
    textColor: parseColor(n['text_color'], theme),
    smallSize: n.d('small_size'),
    largeSize: n.d('large_size'),
    child: childOf(n, 'content'),
  );
  // Around its content, also in a column that stretches its children.
  return Align(alignment: Alignment.centerLeft, widthFactor: 1, heightFactor: 1, child: it);
}

Widget navDrawer(BuildContext context, Node n, ThemeData theme) => NavigationDrawer(
      selectedIndex: n.i('selected_index'),
      backgroundColor: parseColor(n['bgcolor'], theme),
      onDestinationSelected: (i) {
        n.props['selected_index'] = i;
        Scaffold.maybeOf(context)?.closeDrawer();
        n.fire('change', {'selected_index': i});
      },
      children: [
        for (final c in n.children('controls'))
          if (c.type == 'drawerdest')
            NavigationDrawerDestination(
              icon: Icon(parseIcon(c['icon']) ?? Icons.circle_outlined),
              selectedIcon: c['selected_icon'] != null ? Icon(parseIcon(c['selected_icon'])) : null,
              label: Flexible(child: Text(c.s('label', '')!, overflow: TextOverflow.ellipsis)),
            )
          else
            NodeView(c)
      ],
    );

// ------------------------------------------------------------------ tabs
class TabsNode extends StatefulWidget {
  final Node node;
  const TabsNode(this.node, {super.key});

  @override
  State<TabsNode> createState() => _TabsNodeState();
}

class _TabsNodeState extends State<TabsNode> with TickerProviderStateMixin {
  TabController? _ctl;
  int _told = 0;
  Node get n => widget.node;

  void _moved() {
    final i = _ctl!.index;
    if (i == _told) return;
    _told = i;
    n.props['selected_index'] = i;
    n.fire('change', {'selected_index': i});
    setState(() {});
  }

  TabController _controller(int length) {
    final wanted = length == 0 ? 0 : n.i('selected_index', 0)!.clamp(0, length - 1);
    var ctl = _ctl;
    if (ctl == null || ctl.length != length) {
      ctl?.dispose();
      _told = wanted;
      ctl = _ctl = TabController(length: length, initialIndex: wanted, vsync: this)..addListener(_moved);
    } else if (wanted != _told) {          // Python chose another tab
      _told = wanted;
      ctl.animateTo(wanted);
    }
    return ctl;
  }

  @override
  void dispose() {
    _ctl?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final tabs = n.children('tabs');
    if (tabs.isEmpty) return const SizedBox.shrink();
    final ctl = _controller(tabs.length);
    final bar = TabBar(
      controller: ctl,
      isScrollable: n.b('scrollable'),
      tabAlignment: n.b('scrollable') ? TabAlignment.start : null,
      indicatorColor: parseColor(n['indicator_color'], theme),
      labelColor: parseColor(n['label_color'], theme),
      unselectedLabelColor: parseColor(n['unselected_label_color'], theme),
      dividerColor: parseColor(n['divider_color'], theme),
      tabs: [
        for (final t in tabs) Tab(text: t.s('label'), icon: t['icon'] != null ? Icon(parseIcon(t['icon'])) : null)
      ],
    );
    return LayoutBuilder(builder: (context, box) {
      final height = n.d('height');
      if (!box.hasBoundedHeight && height == null) {
        // Inside a screen that scrolls: the open tab takes the height it needs.
        return Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          bar,
          AnimatedSize(
            duration: const Duration(milliseconds: 200),
            alignment: Alignment.topCenter,
            child: KeyedSubtree(
                key: ValueKey(tabs[ctl.index].id), child: childOf(tabs[ctl.index], 'content') ?? const SizedBox.shrink()),
          ),
        ]);
      }
      final column = Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        bar,
        Expanded(
          child: TabBarView(controller: ctl, children: [
            for (final t in tabs) childOf(t, 'content') ?? const SizedBox.shrink(),
          ]),
        ),
      ]);
      return height != null ? SizedBox(height: height, child: column) : column;
    });
  }
}

// ------------------------------------------------------------------ rich text
class RichTextNode extends StatefulWidget {
  final Node node;
  final TextStyle? style;
  const RichTextNode(this.node, this.style, {super.key});

  @override
  State<RichTextNode> createState() => _RichTextNodeState();
}

class _RichTextNodeState extends State<RichTextNode> {
  final List<TapGestureRecognizer> _taps = [];

  void _clear() {
    for (final t in _taps) {
      t.dispose();
    }
    _taps.clear();
  }

  @override
  void dispose() {
    _clear();
    super.dispose();
  }

  InlineSpan _span(dynamic v, ThemeData theme) {
    if (v is! Map) return TextSpan(text: v?.toString());
    final url = v['url']?.toString();
    var style = parseTextStyle(v['style'], theme);
    TapGestureRecognizer? tap;
    if (url != null) {
      tap = TapGestureRecognizer()..onTap = () => openUrl(url);
      _taps.add(tap);
      style = (TextStyle(color: theme.colorScheme.primary, decoration: TextDecoration.underline)).merge(style);
    }
    return TextSpan(
      text: v['text']?.toString(),
      style: style,
      recognizer: tap,
      children: [for (final s in (v['spans'] as List? ?? const [])) _span(s, theme)],
    );
  }

  @override
  Widget build(BuildContext context) {
    _clear();
    final n = widget.node;
    final theme = Theme.of(context);
    final span = TextSpan(
      text: n.s('value', ''),
      style: widget.style,
      children: [for (final s in (n['spans'] as List)) _span(s, theme)],
    );
    if (n.b('selectable')) {
      return SelectableText.rich(span, maxLines: n.i('max_lines'), textAlign: parseTextAlign(n['text_align']));
    }
    return Text.rich(span,
        maxLines: n.i('max_lines'),
        softWrap: !n.b('no_wrap'),
        textAlign: parseTextAlign(n['text_align']),
        overflow: widget.style?.overflow);
  }
}

// ------------------------------------------------------------------ pickers and sheets
DateTime? _date(dynamic v) => v == null ? null : DateTime.tryParse(v.toString());

String _two(int n) => n.toString().padLeft(2, '0');
String isoDate(DateTime d) => '${d.year.toString().padLeft(4, '0')}-${_two(d.month)}-${_two(d.day)}';

TimeOfDay? parseTime(dynamic v) {
  final p = v?.toString().split(':');
  if (p == null || p.length < 2) return null;
  final h = int.tryParse(p[0]), m = int.tryParse(p[1]);
  return h == null || m == null || h > 23 || m > 59 ? null : TimeOfDay(hour: h, minute: m);
}

/// Opens a picker or a sheet for the dialog node [d]. True when it was one of these. [done] runs when it closes.
bool showSpecial(BuildContext context, Node d, NavigatorState navigator, void Function() done) {
  switch (d.type) {
    case 'datepicker':
      final first = _date(d['first_date']) ?? DateTime(1900);
      final last = _date(d['last_date']) ?? DateTime(2100, 12, 31);
      var start = _date(d['value']) ?? _date(d['current_date']) ?? DateTime.now();
      if (start.isBefore(first)) start = first;
      if (start.isAfter(last)) start = last;
      showDatePicker(
        context: context,
        initialDate: start,
        firstDate: first,
        lastDate: last,
        helpText: d.s('help_text'),
        cancelText: d.s('cancel_text'),
        confirmText: d.s('confirm_text'),
        initialEntryMode: d['entry_mode'] == 'input' ? DatePickerEntryMode.input : DatePickerEntryMode.calendar,
      ).then((v) {
        if (v != null) d.fire('change', {'value': isoDate(v)});
        done();
      });
      return true;
    case 'timepicker':
      showTimePicker(
        context: context,
        initialTime: parseTime(d['value']) ?? TimeOfDay.now(),
        helpText: d.s('help_text'),
        cancelText: d.s('cancel_text'),
        confirmText: d.s('confirm_text'),
        builder: (context, child) => MediaQuery(
            data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: d['hour_format'] != 'h12'), child: child!),
      ).then((v) {
        if (v != null) d.fire('change', {'value': '${_two(v.hour)}:${_two(v.minute)}'});
        done();
      });
      return true;
    case 'bottomsheet':
      final theme = Theme.of(context);
      showModalBottomSheet<void>(
        context: context,
        isDismissible: !d.b('modal') && d.b('dismissible', true),
        enableDrag: d.b('draggable', true),
        showDragHandle: d.b('show_drag_handle'),
        isScrollControlled: d.b('scrollable') || d.b('is_scroll_controlled') || d.b('fullscreen'),
        useSafeArea: d.b('use_safe_area', true),
        backgroundColor: parseColor(d['bgcolor'], theme),
        builder: (context) => Padding(
          // Above the keyboard when a field in the sheet is being typed in.
          padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
          child: ListenableBuilder(listenable: d, builder: (_, _) => SizedBox(width: double.infinity, child: childOf(d, 'content'))),
        ),
      ).then((_) => done());
      return true;
  }
  return false;
}

// ------------------------------------------------------------------ the phone's own actions
const _native = MethodChannel('mobix/python');
const _schemes = {'http', 'https', 'mailto', 'tel', 'sms', 'geo'};

/// Opens a link in the browser, the mail app, the dialer or the map. Only these kinds of links.
Future<bool> openUrl(String url) async {
  final uri = Uri.tryParse(url);
  if (uri == null || !_schemes.contains(uri.scheme.toLowerCase())) return false;
  try {
    if (kIsWeb) return browserOpen(uri.toString());
    if (isAndroid) return await _native.invokeMethod<bool>('openUrl', uri.toString()) ?? false;
    final cmd = isWindows
        ? ['rundll32', 'url.dll,FileProtocolHandler', uri.toString()]
        : [isMacOS ? 'open' : 'xdg-open', uri.toString()];
    await Process.start(cmd.first, cmd.sublist(1), mode: ProcessStartMode.detached);
    return true;
  } catch (_) {
    return false;
  }
}

/// Methods Python calls on the page: open_url, copy, share, haptic.
Future<void> pageMethod(String name, Map<String, dynamic> args) async {
  final text = args['text']?.toString() ?? '';
  switch (name) {
    case 'open_url':
      await openUrl(args['url']?.toString() ?? '');
    case 'copy':
      await Clipboard.setData(ClipboardData(text: text));
    case 'share':
      if (isAndroid) {
        await _native.invokeMethod('share', {'text': text, 'title': args['title']?.toString()});
      } else {
        await Clipboard.setData(ClipboardData(text: text));     // the preview window has no share sheet
      }
    case 'haptic':
      await switch (args['kind']) {
        'medium' => HapticFeedback.mediumImpact(),
        'heavy' => HapticFeedback.heavyImpact(),
        'select' => HapticFeedback.selectionClick(),
        _ => HapticFeedback.lightImpact(),
      };
  }
}
