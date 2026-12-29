import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:student_app/core/api_errors.dart';
import 'package:student_app/core/date_format.dart';
import 'package:student_app/core/repositories.dart';
import 'package:student_app/design/theme.dart';
import 'package:student_app/features/auth/auth_controller.dart';

class OperatorShell extends StatelessWidget {
  const OperatorShell({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final loc = GoRouterState.of(context).matchedLocation;
    final index = loc.startsWith('/operator/manual') ? 1 : 0;
    return Scaffold(
      body: child,
      bottomNavigationBar: NavigationBar(
        selectedIndex: index,
        onDestinationSelected: (i) {
          context.go(i == 0 ? '/operator' : '/operator/manual');
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.qr_code_scanner_outlined),
            selectedIcon: Icon(Icons.qr_code_scanner),
            label: 'Skan',
          ),
          NavigationDestination(
            icon: Icon(Icons.keyboard_outlined),
            selectedIcon: Icon(Icons.keyboard),
            label: 'Əl ilə',
          ),
        ],
      ),
    );
  }
}

class OperatorScanScreen extends ConsumerStatefulWidget {
  const OperatorScanScreen({super.key});

  @override
  ConsumerState<OperatorScanScreen> createState() => _OperatorScanScreenState();
}

class _OperatorScanScreenState extends ConsumerState<OperatorScanScreen> {
  final _controller = MobileScannerController(detectionSpeed: DetectionSpeed.normal);
  bool _busy = false;
  Map<String, dynamic>? _last;
  String? _error;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _onDetect(BarcodeCapture capture) async {
    if (_busy) return;
    final raw = capture.barcodes.firstOrNull?.rawValue;
    if (raw == null || raw.isEmpty) return;
    if (!raw.toUpperCase().startsWith('IMT|') && !raw.contains('/bilet/')) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await _controller.stop();
      final data = await ref.read(operatorRepositoryProvider).verify(qrPayload: raw);
      if (mounted) setState(() => _last = data);
    } catch (e) {
      if (mounted) setState(() => _error = apiErrorMessage(e, fallback: 'Yoxlama alınmadı'));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _checkIn() async {
    final qr = _last?['admit_qr_payload'] as String?;
    final orderId = _last?['order_id'] as int?;
    if (qr == null && orderId == null) return;
    setState(() => _busy = true);
    try {
      final data = await ref.read(operatorRepositoryProvider).checkIn(
            qrPayload: qr,
            orderId: orderId,
          );
      if (mounted) {
        setState(() => _last = data);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(data['message'] as String? ?? 'Giriş qeydə alındı')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e, fallback: 'Check-in alınmadı'))),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _resumeScan() async {
    setState(() {
      _last = null;
      _error = null;
    });
    await _controller.start();
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final user = ref.watch(authStateProvider).asData?.value;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Bilet yoxlama'),
        actions: [
          IconButton(
            tooltip: 'Çıxış',
            onPressed: () async {
              await ref.read(authStateProvider.notifier).logout();
              if (context.mounted) context.go('/onboarding');
            },
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: Align(
              alignment: Alignment.centerLeft,
              child: Text(
                '${user?.fullName ?? ''} · ${user?.role ?? ''}',
                style: TextStyle(color: c.muted),
              ),
            ),
          ),
          Expanded(
            flex: 5,
            child: _last == null
                ? Stack(
                    fit: StackFit.expand,
                    children: [
                      MobileScanner(controller: _controller, onDetect: _onDetect),
                      if (_busy)
                        Container(
                          color: Colors.black45,
                          child: const Center(child: CircularProgressIndicator()),
                        ),
                      if (_error != null)
                        Align(
                          alignment: Alignment.bottomCenter,
                          child: Container(
                            margin: const EdgeInsets.all(16),
                            padding: const EdgeInsets.all(12),
                            color: c.danger.withValues(alpha: 0.9),
                            child: Text(_error!, style: const TextStyle(color: Colors.white)),
                          ),
                        ),
                    ],
                  )
                : _VerifyResultCard(
                    data: _last!,
                    busy: _busy,
                    onCheckIn: _checkIn,
                    onRescan: _resumeScan,
                  ),
          ),
        ],
      ),
    );
  }
}

class OperatorManualScreen extends ConsumerStatefulWidget {
  const OperatorManualScreen({super.key});

  @override
  ConsumerState<OperatorManualScreen> createState() => _OperatorManualScreenState();
}

class _OperatorManualScreenState extends ConsumerState<OperatorManualScreen> {
  final _orderCtrl = TextEditingController();
  final _qrCtrl = TextEditingController();
  bool _busy = false;
  Map<String, dynamic>? _last;
  String? _error;

  @override
  void dispose() {
    _orderCtrl.dispose();
    _qrCtrl.dispose();
    super.dispose();
  }

  Future<void> _verify() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final orderId = int.tryParse(_orderCtrl.text.trim());
      final qr = _qrCtrl.text.trim();
      final data = await ref.read(operatorRepositoryProvider).verify(
            orderId: orderId,
            qrPayload: qr.isEmpty ? null : qr,
          );
      setState(() => _last = data);
    } catch (e) {
      setState(() => _error = apiErrorMessage(e, fallback: 'Yoxlama alınmadı'));
    } finally {
      setState(() => _busy = false);
    }
  }

  Future<void> _checkIn() async {
    final qr = _last?['admit_qr_payload'] as String?;
    final orderId = _last?['order_id'] as int?;
    setState(() => _busy = true);
    try {
      final data = await ref.read(operatorRepositoryProvider).checkIn(qrPayload: qr, orderId: orderId);
      setState(() => _last = data);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(apiErrorMessage(e))),
        );
      }
    } finally {
      setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Əl ilə yoxlama')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text(
            'Çap olunmuş biletdən sifariş nömrəsi və ya QR mətnini daxil edin.',
            style: TextStyle(color: c.muted, height: 1.4),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _orderCtrl,
            decoration: const InputDecoration(labelText: 'Sifariş №'),
            keyboardType: TextInputType.number,
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _qrCtrl,
            decoration: const InputDecoration(labelText: 'QR mətni (IMT|…)'),
          ),
          const SizedBox(height: 16),
          FilledButton(
            onPressed: _busy ? null : _verify,
            child: _busy
                ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))
                : const Text('Yoxla'),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            Text(_error!, style: TextStyle(color: c.danger)),
          ],
          if (_last != null) ...[
            const SizedBox(height: 20),
            _VerifyResultCard(
              data: _last!,
              busy: _busy,
              onCheckIn: _checkIn,
              onRescan: () => setState(() => _last = null),
            ),
          ],
        ],
      ),
    );
  }
}

class _VerifyResultCard extends StatelessWidget {
  const _VerifyResultCard({
    required this.data,
    required this.busy,
    required this.onCheckIn,
    required this.onRescan,
  });

  final Map<String, dynamic> data;
  final bool busy;
  final VoidCallback onCheckIn;
  final VoidCallback onRescan;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final valid = data['valid'] == true;
    final already = data['already_checked_in'] == true;
    DateTime? scheduled;
    final rawSched = data['scheduled_at'];
    if (rawSched is String) scheduled = DateTime.tryParse(rawSched);

    return Container(
      margin: const EdgeInsets.all(16),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: valid ? c.success.withValues(alpha: 0.5) : c.danger.withValues(alpha: 0.5)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            data['message'] as String? ?? '',
            style: TextStyle(
              fontWeight: FontWeight.w800,
              fontSize: 16,
              color: valid ? c.success : c.danger,
            ),
          ),
          const SizedBox(height: 12),
          Text(data['student_name'] as String? ?? '—', style: TextStyle(fontWeight: FontWeight.w800, color: c.ink, fontSize: 18)),
          Text('Kod: ${data['student_number'] ?? '—'}', style: TextStyle(color: c.muted)),
          if (data['room_name'] != null)
            Text('Otaq ${data['room_name']} · Yer ${data['seat_number']}',
                style: TextStyle(fontWeight: FontWeight.w800, color: c.brand, fontSize: 18)),
          const SizedBox(height: 8),
          Text(data['exam_title'] as String? ?? '', style: TextStyle(color: c.ink, fontWeight: FontWeight.w600)),
          if (scheduled != null) Text(formatDateTime(scheduled), style: TextStyle(color: c.muted)),
          Text(
            [data['city'], data['venue']].whereType<String>().where((e) => e.isNotEmpty).join(' · '),
            style: TextStyle(color: c.muted),
          ),
          const SizedBox(height: 16),
          if (valid && !already)
            FilledButton(
              onPressed: busy ? null : onCheckIn,
              child: const Text('Girişi qeydə al'),
            ),
          const SizedBox(height: 8),
          OutlinedButton(onPressed: onRescan, child: const Text('Növbəti skan')),
        ],
      ),
    );
  }
}
