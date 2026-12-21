// The Mobix shop template's home screen written directly in Flutter (Dart), with no Python.
// CI builds it next to the Mobix APK and measures both on the same emulator: this is the
// "plain Flutter" line in Mobix's comparison table.

import 'package:flutter/material.dart';

void main() => runApp(const ShopApp());

const _accent = Color(0xFFF97316);

class ShopApp extends StatelessWidget {
  const ShopApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
            colorSchemeSeed: _accent, useMaterial3: true, scaffoldBackgroundColor: const Color(0xFFF4F6F9)),
        home: const Home(),
      );
}

class Product {
  final String name;
  final double rating;
  final int price;
  final IconData icon;
  final List<Color> colors;
  const Product(this.name, this.rating, this.price, this.icon, this.colors);
}

const _violet = [Color(0xFF6366F1), Color(0xFF8B5CF6)];
const _blue = [Color(0xFF0EA5E9), Color(0xFF2563EB)];
const _red = [Color(0xFFF43F5E), Color(0xFFE11D48)];
const _green = [Color(0xFF10B981), Color(0xFF059669)];

const _products = [
  Product('Pixel Lite', 4.6, 299, Icons.smartphone, _violet),
  Product('Galaxy Mini', 4.4, 349, Icons.smartphone, _violet),
  Product('Air Book 13', 4.8, 999, Icons.laptop, _blue),
  Product('Studio Pods', 4.3, 129, Icons.headphones, _red),
  Product('Fit Watch', 4.5, 199, Icons.watch, _green),
  Product('Note Pad 11', 4.2, 449, Icons.tablet, _blue),
];

class Home extends StatefulWidget {
  const Home({super.key});

  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  int _tab = 0;
  int _category = 0;
  int _cart = 12;

  Widget _banner(String title, String text, IconData icon, List<Color> colors) => Container(
        margin: const EdgeInsets.symmetric(horizontal: 6),
        padding: const EdgeInsets.all(20),
        decoration: BoxDecoration(borderRadius: BorderRadius.circular(22), gradient: LinearGradient(colors: colors)),
        child: Row(children: [
          Expanded(
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Text(title, style: const TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w800)),
                  Text(text, style: const TextStyle(color: Colors.white70)),
                  const SizedBox(height: 10),
                  FilledButton(
                      onPressed: () {},
                      style: FilledButton.styleFrom(backgroundColor: Colors.white, foregroundColor: colors[1]),
                      child: const Text('Explore')),
                ]),
          ),
          Icon(icon, size: 72, color: Colors.white54),
        ]),
      );

  Widget _card(Product p) => Card(
        color: Colors.white,
        elevation: 0,
        child: Padding(
          padding: const EdgeInsets.all(10),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Expanded(
              child: Container(
                decoration:
                    BoxDecoration(borderRadius: BorderRadius.circular(14), gradient: LinearGradient(colors: p.colors)),
                child: Center(child: Icon(p.icon, size: 48, color: Colors.white)),
              ),
            ),
            const SizedBox(height: 8),
            Text(p.name, style: const TextStyle(fontWeight: FontWeight.w600)),
            Row(children: [const Icon(Icons.star, size: 14, color: Color(0xFFF59E0B)), Text(' ${p.rating}')]),
            Row(children: [
              Expanded(
                  child: Text('\$${p.price}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800))),
              IconButton.filled(
                  onPressed: () => setState(() => _cart++),
                  icon: const Icon(Icons.add),
                  style: IconButton.styleFrom(backgroundColor: _accent)),
            ]),
          ]),
        ),
      );

  @override
  Widget build(BuildContext context) {
    const categories = ['All', 'Phones', 'Laptops', 'Audio', 'Watches'];
    return Scaffold(
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(18), children: [
          Row(children: [
            const Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('Hello! What are you looking for?', style: TextStyle(color: Color(0xFF64748B))),
                Text('Discover', style: TextStyle(fontSize: 28, fontWeight: FontWeight.w800)),
              ]),
            ),
            Badge(
                label: Text('$_cart'),
                child: const CircleAvatar(backgroundColor: Colors.white, child: Icon(Icons.shopping_bag))),
          ]),
          const SizedBox(height: 16),
          const SearchBar(
              hintText: 'Search products', leading: Icon(Icons.search), elevation: WidgetStatePropertyAll(0)),
          const SizedBox(height: 14),
          SizedBox(
            height: 170,
            child: PageView(controller: PageController(viewportFraction: 0.85), children: [
              _banner('New laptops', 'Light, fast and silent', Icons.laptop, _blue),
              _banner('Sound week', 'Up to 30% off', Icons.headphones, _red),
              _banner('Smart watches', 'Track every step', Icons.watch, _green),
            ]),
          ),
          const SizedBox(height: 20),
          const Text('Categories', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
          const SizedBox(height: 10),
          SizedBox(
            height: 40,
            child: ListView(scrollDirection: Axis.horizontal, children: [
              for (var i = 0; i < categories.length; i++)
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                      label: Text(categories[i]),
                      selected: _category == i,
                      onSelected: (_) => setState(() => _category = i)),
                ),
            ]),
          ),
          const SizedBox(height: 20),
          const Text('Popular', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
          const SizedBox(height: 10),
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 12,
            crossAxisSpacing: 12,
            childAspectRatio: 0.74,
            children: [for (final p in _products) _card(p)],
          ),
        ]),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.storefront), label: 'Shop'),
          NavigationDestination(icon: Icon(Icons.shopping_bag), label: 'Cart'),
          NavigationDestination(icon: Icon(Icons.receipt_long), label: 'Orders'),
          NavigationDestination(icon: Icon(Icons.person), label: 'Profile'),
        ],
      ),
    );
  }
}
