import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mobix_client/src/app.dart';
import 'package:mobix_client/src/build.dart';
import 'package:mobix_client/src/media.dart';
import 'package:mobix_client/src/more.dart';
import 'package:mobix_client/src/node.dart';
import 'package:mobix_client/src/phone.dart';
import 'package:mobix_client/src/window.dart';
import 'package:mobix_client/src/wire.dart';

/// Defs like Python sends them; the first one is drawn.
Future<(Store, List)> draw(WidgetTester t, List defs) async {
  final sent = [];
  final store = Store(sent.add)..applyPatch(defs, [], []);
  await t.pumpWidget(MaterialApp(home: Scaffold(body: SingleChildScrollView(child: NodeView(store.nodes[defs.first[0]]!)))));
  return (store, sent);
}

void main() {
  testWidgets('tabs: a tap tells Python, and Python can choose a tab', (t) async {
    final (store, sent) = await draw(t, [
      [10, 'tabs', {'tabs': [Ref(11), Ref(12)], 'on_change': true}],
      [11, 'tab', {'label': 'New', 'content': Ref(13)}],
      [12, 'tab', {'label': 'Done', 'content': Ref(14)}],
      [13, 'text', {'value': 'first'}],
      [14, 'text', {'value': 'second'}],
    ]);
    expect(find.text('first'), findsOneWidget);
    await t.tap(find.text('Done'));
    await t.pumpAndSettle();
    expect(find.text('second'), findsOneWidget);
    expect(sent, [['e', 10, 'change', {'selected_index': 1}]]);
    store.applyPatch([], [[10, {'selected_index': 0}]], []);
    await t.pumpAndSettle();
    expect(find.text('first'), findsOneWidget);
  });

  testWidgets('radio buttons in a group', (t) async {
    final (_, sent) = await draw(t, [
      [10, 'radiogroup', {'content': Ref(11), 'value': 's'}],
      [11, 'column', {'controls': [Ref(12), Ref(13)]}],
      [12, 'radio', {'value': 's', 'label': 'Small'}],
      [13, 'radio', {'value': 'l', 'label': 'Large'}],
    ]);
    await t.tap(find.text('Large'));
    await t.pump();
    expect(sent, [['e', 10, 'change', {'value': 'l'}]]);
  });

  testWidgets('a date is picked and comes back as text', (t) async {
    final sent = [];
    final store = Store(sent.add)
      ..applyPatch([[10, 'datepicker', {'value': '2026-12-22', 'last_date': '2026-12-31'}]], [], []);
    var done = 0;
    final key = GlobalKey<NavigatorState>();
    await t.pumpWidget(MaterialApp(navigatorKey: key, home: const Scaffold()));
    expect(showSpecial(key.currentContext!, store.nodes[10]!, key.currentState!, () => done++), isTrue);
    await t.pumpAndSettle();
    await t.tap(find.text('24'));
    await t.tap(find.text('OK'));
    await t.pumpAndSettle();
    expect(sent, [['e', 10, 'change', {'value': '2026-12-24'}]]);
    expect(done, 1);
  });

  testWidgets('Python closes a dialog and opens it again', (t) async {
    final conn = Connection('127.0.0.1', 1);
    await t.pumpWidget(MobixClient(connection: conn, window: WindowSync(), onClosed: () {}));
    void patch(List defs, List updates) => conn.deliver(['p', defs, updates, []]);
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(const MethodChannel('window_manager'), (_) async => null);
    patch([
      [1, 'page', {'views': [Ref(2)], 'dialogs': [Ref(4), Ref(6)]}],
      [2, 'view', {'route': '/', 'controls': [Ref(3)]}],
      [3, 'text', {'value': 'screen'}],
      [4, 'alertdialog', {'open': true, 'title': Ref(5)}],
      [5, 'text', {'value': 'Delete?'}],
      [6, 'bottomsheet', {'content': Ref(7)}],
      [7, 'text', {'value': 'sheet'}],
    ], []);
    await t.pumpAndSettle();
    await t.pumpAndSettle();
    expect(find.text('Delete?'), findsOneWidget);
    patch([], [[4, {'open': false}]]);
    await t.pumpAndSettle();
    expect(find.text('Delete?'), findsNothing);
    patch([], [[4, {'open': true}]]);
    await t.pumpAndSettle();
    expect(find.text('Delete?'), findsOneWidget);
    patch([], [[4, {'open': false}], [6, {'open': true}]]);
    await t.pumpAndSettle();
    expect(find.text('Delete?'), findsNothing);
    expect(find.text('sheet'), findsOneWidget);
    patch([], [[6, {'open': false}]]);
    await t.pumpAndSettle();
    expect(find.text('sheet'), findsNothing);
    expect(find.text('screen'), findsOneWidget);
  });

  testWidgets('what is typed reaches Python without an on_change', (t) async {
    final sent = [];
    final store = Store(sent.add)..applyPatch([[10, 'textfield', {'label': 'Title'}]], [], []);
    await t.pumpWidget(MaterialApp(home: Scaffold(body: NodeView(store.nodes[10]!))));
    await t.enterText(find.byType(TextField), 'Milk');
    expect(sent, [['e', 10, 'change', {'value': 'Milk'}]]);
  });

  testWidgets('a wrapped row keeps its alignment', (t) async {
    final store = Store((_) {})
      ..applyPatch([
        [10, 'row', {'wrap': true, 'alignment': 'end', 'controls': [Ref(11)]}],
        [11, 'text', {'value': 'mine'}],
      ], [], []);
    await t.pumpWidget(MaterialApp(home: ListView(children: [NodeView(store.nodes[10]!)])));
    expect(t.getTopRight(find.text('mine')).dx, 800);
  });

  test('times', () {
    expect(parseTime('09:05:00'), const TimeOfDay(hour: 9, minute: 5));
    expect(parseTime('25:00'), isNull);
    expect(parseTime(null), isNull);
  });

  test('only web, mail, phone and map links open', () async {
    expect(await openUrl('javascript:alert(1)'), isFalse);
    expect(await openUrl('file:///etc/passwd'), isFalse);
  });

  testWidgets('a web page and a video take their place in a screen that scrolls', (t) async {
    final (store, _) = await draw(t, [
      [10, 'column', {'controls': [Ref(11), Ref(12)]}],
      [11, 'webview', {'url': 'https://example.com/', 'height': 200}],
      [12, 'video', {'src': 'https://example.com/a.mp4', 'width': 320}],
    ]);
    expect(find.text('https://example.com/'), findsOneWidget);
    expect(t.getSize(find.byType(WebViewNode)).height, 200);
    expect(t.getSize(find.byType(VideoNode)), const Size(320, 180));      // 16:9 until the video says otherwise
    store.applyPatch([], [[11, {'url': 'https://example.com/two'}]], []);
    await t.pump();
    expect(find.text('https://example.com/two'), findsOneWidget);
  });

  test('how far a video is', () {
    expect([clock(0), clock(61999), clock(3723000)], ['0:00', '1:01', '1:02:03']);
  });

  test('picked files go to the computer in pieces, then the copy on the phone is deleted', () async {
    final dir = Directory.systemTemp.createTempSync('mobix-test');
    final f = File('${dir.path}/a.bin')..writeAsBytesSync(List.filled(2500000, 7));
    final sent = [];
    final out = await sendFiles(5, [{'path': f.path, 'name': 'a.bin', 'size': 2500000}], sent.add);
    expect([for (final m in sent) (m[1], m[2], (m[3] as List).length)], [(5, 0, 1048576), (5, 0, 1048576), (5, 0, 402848)]);
    expect(out, [{'path': null, 'name': 'a.bin', 'size': 2500000}]);
    expect(dir.existsSync(), isFalse);
  });

  test('a phone question on a computer is answered, not lost', () async {
    final sent = [];
    await phoneRequest({'call': 3, 'method': 'location', 'args': {}}, remote: false, send: sent.add);
    expect(sent.single[3]['call'], 3);
    expect(sent.single[3]['error'], 'unsupported');
  });
}
