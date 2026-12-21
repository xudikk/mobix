// The client's copy of the Python controls: one Node per control, kept in step by patches.

import 'package:flutter/foundation.dart';

import 'wire.dart';

typedef MethodHandler = Future<dynamic> Function(String name, Map<String, dynamic> args);

class Node extends ChangeNotifier {
  final int id;
  final String type;
  final Store store;
  final Map<String, dynamic> props;
  Node? parent;
  final List<MethodHandler> _methods = [];

  Node(this.id, this.type, this.store, this.props);

  dynamic operator [](String name) => props[name];

  Node? child(String name) {
    final v = props[name];
    return v is Ref ? store.nodes[v.id] : null;
  }

  List<Node> children(String name) {
    final v = props[name];
    if (v is! List) return const [];
    final out = <Node>[];
    for (final x in v) {
      if (x is Ref) {
        final n = store.nodes[x.id];
        if (n != null && n.visible) out.add(n);
      }
    }
    return out;
  }

  bool get visible => props['visible'] != false;
  bool get disabled => props['disabled'] == true;

  double? d(String name, [double? fallback]) {
    final v = props[name];
    return v is num ? v.toDouble() : fallback;
  }

  int? i(String name, [int? fallback]) {
    final v = props[name];
    return v is num ? v.toInt() : fallback;
  }

  String? s(String name, [String? fallback]) {
    final v = props[name];
    return v == null ? fallback : v.toString();
  }

  bool b(String name, [bool fallback = false]) {
    final v = props[name];
    return v is bool ? v : fallback;
  }

  bool has(String event) => props['on_$event'] == true;

  void fire(String event, [dynamic data]) => store.send(['e', id, event, data]);

  void addMethodHandler(MethodHandler h) => _methods.add(h);
  void removeMethodHandler(MethodHandler h) => _methods.remove(h);

  Future<void> invoke(String name, Map<String, dynamic> args) async {
    for (final h in List.of(_methods)) {
      await h(name, args);
    }
  }

  void changed(Set<String> names) {
    notifyListeners();
    // A parent lays its children out by their expand / position, so it redraws too.
    if (parent != null &&
        names.any((n) =>
            n == 'expand' || n == 'left' || n == 'top' || n == 'right' || n == 'bottom' || n == 'visible')) {
      parent!.notifyListeners();
    }
  }
}

class Store extends ChangeNotifier {
  final Map<int, Node> nodes = {};
  final void Function(dynamic msg) send;
  int patches = 0;

  Store(this.send);

  Node? get page => nodes[1];

  void _adopt(Node owner, dynamic v) {
    if (v is Ref) {
      final c = nodes[v.id];
      if (c != null) c.parent = owner;
    } else if (v is List) {
      for (final x in v) {
        _adopt(owner, x);
      }
    } else if (v is Map) {
      for (final x in v.values) {
        _adopt(owner, x);
      }
    }
  }

  /// ["p", defs, updates, drops]
  void applyPatch(List defs, List updates, List drops) {
    patches++;
    final created = <Node>[];
    for (final d in defs) {
      final id = d[0] as int;
      final props = Map<String, dynamic>.from(d[2] as Map);
      final old = nodes[id];
      if (old != null && old.type == d[1]) {
        old.props
          ..clear()
          ..addAll(props);
        created.add(old);
        old.changed(props.keys.toSet());
      } else {
        final n = Node(id, d[1] as String, this, props);
        nodes[id] = n;
        created.add(n);
      }
    }
    for (final n in created) {
      n.props.forEach((k, v) => _adopt(n, v));
    }
    for (final u in updates) {
      final n = nodes[u[0] as int];
      if (n == null) continue;
      final changes = Map<String, dynamic>.from(u[1] as Map);
      changes.forEach((k, v) {
        if (v == null) {
          n.props.remove(k);
        } else {
          n.props[k] = v;
          _adopt(n, v);
        }
      });
      n.changed(changes.keys.toSet());
    }
    for (final id in drops) {
      nodes.remove(id);
    }
    if (defs.isNotEmpty && defs.any((d) => d[0] == 1)) notifyListeners();
  }
}
