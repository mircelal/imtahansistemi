import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:student_app/design/theme.dart';

/// Şagird iştirakçıların ilk neçə faizindədir (1/100 → 1).
int? topPercent(Object? rank, Object? total) {
  if (rank is! num || total is! num || rank < 1 || total < 1) return null;
  return (100 * rank / total - 1e-9).ceil().clamp(1, 100);
}

/// Score color bands — readable on both light cards and dark surfaces.
Color scoreTone(AppPalette c, double? percent) {
  if (percent == null) return c.muted;
  if (percent >= 85) return c.success;
  if (percent >= 70) return c.brand;
  if (percent >= 50) return c.warning;
  return c.danger;
}

String scoreBandLabel(String? band) => switch (band) {
      'excellent' => 'Əla səviyyə',
      'good' => 'Yaxşı',
      'developing' => 'İnkişafda',
      'needs_support' => 'Dəstək lazımdır',
      _ => 'Səviyyə',
    };

/// Apple Fitness–style circular score with gradient arc and crisp center type.
class ScoreRing extends StatelessWidget {
  const ScoreRing({
    super.key,
    required this.percent,
    this.size = 120,
    this.label = 'Ortalama',
    this.subtitle,
    this.compact = false,
  });

  final double? percent;
  final double size;
  final String label;
  final String? subtitle;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final tone = scoreTone(c, percent);
    final p = ((percent ?? 0).clamp(0, 100)) / 100.0;
    final stroke = size < 80 ? 6.5 : (size < 120 ? 9.0 : 11.0);
    final valueSize = compact ? size * 0.26 : size * 0.24;

    return SizedBox(
      width: size,
      height: size,
      child: Stack(
        alignment: Alignment.center,
        children: [
          CustomPaint(
            size: Size.square(size),
            painter: _ScoreRingPainter(
              progress: percent == null ? 0 : p,
              trackColor: c.line.withValues(alpha: 0.85),
              startColor: Color.lerp(tone, c.brand, 0.35)!,
              endColor: tone,
              strokeWidth: stroke,
            ),
          ),
          Padding(
            padding: EdgeInsets.symmetric(horizontal: size * 0.14),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  percent != null ? _fmtPercent(percent!) : '—',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: valueSize,
                    fontWeight: FontWeight.w700,
                    letterSpacing: -0.8,
                    height: 1.0,
                    color: c.ink,
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
                if (label.isNotEmpty) ...[
                  SizedBox(height: size * 0.02),
                  Text(
                    label,
                    textAlign: TextAlign.center,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: math.max(10, size * 0.09),
                      fontWeight: FontWeight.w600,
                      letterSpacing: 0.2,
                      color: c.muted,
                    ),
                  ),
                ],
                if (subtitle != null && subtitle!.isNotEmpty) ...[
                  SizedBox(height: size * 0.015),
                  Text(
                    subtitle!,
                    textAlign: TextAlign.center,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: math.max(9, size * 0.08),
                      fontWeight: FontWeight.w700,
                      color: tone,
                    ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  static String _fmtPercent(double v) {
    if (v == v.roundToDouble()) return '${v.toStringAsFixed(0)}%';
    return '${v.toStringAsFixed(1)}%';
  }
}

class _ScoreRingPainter extends CustomPainter {
  _ScoreRingPainter({
    required this.progress,
    required this.trackColor,
    required this.startColor,
    required this.endColor,
    required this.strokeWidth,
  });

  final double progress;
  final Color trackColor;
  final Color startColor;
  final Color endColor;
  final double strokeWidth;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = (size.shortestSide - strokeWidth) / 2;
    const start = -math.pi / 2;

    final track = Paint()
      ..color = trackColor
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeWidth
      ..strokeCap = StrokeCap.round;
    canvas.drawCircle(center, radius, track);

    if (progress <= 0) return;

    final rect = Rect.fromCircle(center: center, radius: radius);
    final sweep = 2 * math.pi * progress.clamp(0.0, 1.0);
    final paint = Paint()
      ..shader = SweepGradient(
        startAngle: 0,
        endAngle: 2 * math.pi,
        colors: [startColor, endColor, startColor],
        stops: const [0.0, 0.55, 1.0],
        transform: const GradientRotation(-math.pi / 2),
      ).createShader(rect)
      ..style = PaintingStyle.stroke
      ..strokeWidth = strokeWidth
      ..strokeCap = StrokeCap.round;

    canvas.drawArc(rect, start, sweep, false, paint);
  }

  @override
  bool shouldRepaint(covariant _ScoreRingPainter old) =>
      old.progress != progress ||
      old.trackColor != trackColor ||
      old.startColor != startColor ||
      old.endColor != endColor ||
      old.strokeWidth != strokeWidth;
}

/// Apple Health–style summary header for Nəticələr.
class ResultsHeroHeader extends StatelessWidget {
  const ResultsHeroHeader({
    super.key,
    required this.percent,
    required this.title,
    this.band,
    this.subtitle,
    required this.metrics,
  });

  final double? percent;
  final String title;
  final String? band;
  final String? subtitle;
  final List<({String label, String value})> metrics;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final tone = scoreTone(c, percent);
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(20, 22, 20, 18),
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(28),
        border: Border.all(color: c.line.withValues(alpha: isDark ? 0.9 : 1)),
        boxShadow: isDark
            ? null
            : [
                BoxShadow(
                  color: c.brand.withValues(alpha: 0.06),
                  blurRadius: 28,
                  offset: const Offset(0, 12),
                ),
                BoxShadow(
                  color: Colors.black.withValues(alpha: 0.04),
                  blurRadius: 8,
                  offset: const Offset(0, 2),
                ),
              ],
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            c.card,
            Color.lerp(c.card, c.brandSoft, isDark ? 0.35 : 0.55)!,
          ],
        ),
      ),
      child: Column(
        children: [
          Row(
            children: [
              Text(
                'PERFORMANS',
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 1.4,
                  color: c.muted,
                ),
              ),
              const Spacer(),
              if (band != null && band!.isNotEmpty)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                  decoration: BoxDecoration(
                    color: tone.withValues(alpha: isDark ? 0.18 : 0.12),
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: Text(
                    scoreBandLabel(band),
                    style: TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w700,
                      color: tone,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 18),
          ScoreRing(
            percent: percent,
            size: 148,
            label: title,
            subtitle: subtitle,
          ),
          if (metrics.isNotEmpty) ...[
            const SizedBox(height: 22),
            Container(height: 1, color: c.line.withValues(alpha: 0.9)),
            const SizedBox(height: 14),
            Row(
              children: [
                for (var i = 0; i < metrics.length; i++) ...[
                  if (i > 0)
                    Container(
                      width: 1,
                      height: 36,
                      margin: const EdgeInsets.symmetric(horizontal: 4),
                      color: c.line,
                    ),
                  Expanded(
                    child: Column(
                      children: [
                        Text(
                          metrics[i].label,
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                            letterSpacing: 0.1,
                            color: c.muted,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          metrics[i].value,
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -0.4,
                            color: c.ink,
                            fontFeatures: const [FontFeature.tabularFigures()],
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class SectionCard extends StatelessWidget {
  const SectionCard({super.key, required this.title, required this.child, this.trailing});
  final String title;
  final Widget child;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: c.line),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(title, style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: c.ink)),
              const Spacer(),
              if (trailing != null) trailing!,
            ],
          ),
          const SizedBox(height: 14),
          child,
        ],
      ),
    );
  }
}

class ProgressTrendChart extends StatelessWidget {
  const ProgressTrendChart({super.key, required this.points});
  final List<({String label, double percent})> points;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    if (points.isEmpty) {
      return Text('Trend üçün kifayət qədər nəticə yoxdur', style: TextStyle(color: c.muted));
    }
    return SizedBox(
      height: 180,
      child: LineChart(
        LineChartData(
          minY: 0,
          maxY: 100,
          gridData: FlGridData(
            show: true,
            drawVerticalLine: false,
            horizontalInterval: 25,
            getDrawingHorizontalLine: (_) => FlLine(color: c.line, strokeWidth: 1),
          ),
          borderData: FlBorderData(show: false),
          titlesData: FlTitlesData(
            topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
            rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
            leftTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 32,
                interval: 25,
                getTitlesWidget: (v, _) => Text(
                  '${v.toInt()}',
                  style: TextStyle(color: c.muted, fontSize: 10),
                ),
              ),
            ),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                interval: 1,
                getTitlesWidget: (v, meta) {
                  final i = v.toInt();
                  if (i < 0 || i >= points.length) return const SizedBox.shrink();
                  return Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(
                      points[i].label,
                      style: TextStyle(color: c.muted, fontSize: 10),
                    ),
                  );
                },
              ),
            ),
          ),
          lineTouchData: LineTouchData(
            touchTooltipData: LineTouchTooltipData(
              getTooltipColor: (_) => c.brandDark,
              getTooltipItems: (spots) => spots
                  .map(
                    (s) => LineTooltipItem(
                      '${s.y.toStringAsFixed(1)}%',
                      TextStyle(color: c.onBrand, fontWeight: FontWeight.w700),
                    ),
                  )
                  .toList(),
            ),
          ),
          lineBarsData: [
            LineChartBarData(
              spots: [
                for (var i = 0; i < points.length; i++) FlSpot(i.toDouble(), points[i].percent),
              ],
              isCurved: true,
              color: c.brand,
              barWidth: 3.5,
              isStrokeCapRound: true,
              dotData: FlDotData(
                show: true,
                getDotPainter: (s, p, b, i) => FlDotCirclePainter(
                  radius: 4,
                  color: c.card,
                  strokeWidth: 2.5,
                  strokeColor: c.brand,
                ),
              ),
              belowBarData: BarAreaData(
                show: true,
                gradient: LinearGradient(
                  colors: [c.brand.withValues(alpha: 0.28), c.brand.withValues(alpha: 0.02)],
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class SubjectBars extends StatelessWidget {
  const SubjectBars({super.key, required this.items});
  final List<({String name, double? percent})> items;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    if (items.isEmpty) {
      return Text('Fənn bölgüsü yoxdur', style: TextStyle(color: c.muted));
    }
    return Column(
      children: [
        for (final item in items) ...[
          Row(
            children: [
              Expanded(
                flex: 3,
                child: Text(
                  item.name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: c.ink, fontWeight: FontWeight.w600, fontSize: 13),
                ),
              ),
              Text(
                item.percent != null ? '${item.percent!.toStringAsFixed(0)}%' : '—',
                style: TextStyle(color: scoreTone(c, item.percent), fontWeight: FontWeight.w800, fontSize: 13),
              ),
            ],
          ),
          const SizedBox(height: 6),
          ClipRRect(
            borderRadius: BorderRadius.circular(999),
            child: LinearProgressIndicator(
              value: ((item.percent ?? 0) / 100).clamp(0.0, 1.0),
              minHeight: 8,
              backgroundColor: c.line,
              color: scoreTone(c, item.percent),
            ),
          ),
          const SizedBox(height: 12),
        ],
      ],
    );
  }
}

class CohortCompareRow extends StatelessWidget {
  const CohortCompareRow({
    super.key,
    required this.mine,
    required this.avg,
    required this.median,
  });
  final double? mine;
  final double? avg;
  final double? median;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    return Row(
      children: [
        Expanded(child: _pill(c, 'Siz', mine, c.brand)),
        const SizedBox(width: 8),
        Expanded(child: _pill(c, 'Orta', avg, c.info)),
        const SizedBox(width: 8),
        Expanded(child: _pill(c, 'Median', median, c.accent)),
      ],
    );
  }

  Widget _pill(AppPalette c, String label, double? v, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 8),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Column(
        children: [
          Text(label, style: TextStyle(color: c.muted, fontSize: 11, fontWeight: FontWeight.w600)),
          const SizedBox(height: 4),
          Text(
            v != null ? '${v.toStringAsFixed(1)}%' : '—',
            style: TextStyle(color: color, fontWeight: FontWeight.w800, fontSize: 16),
          ),
        ],
      ),
    );
  }
}

class StatChip extends StatelessWidget {
  const StatChip({super.key, required this.label, required this.value, this.color});
  final String label;
  final String value;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final c = AppPalette.of(context);
    final accent = color ?? c.brand;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: c.card,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: c.line),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: TextStyle(color: c.muted, fontSize: 11, fontWeight: FontWeight.w600)),
          const SizedBox(height: 2),
          Text(value, style: TextStyle(color: accent, fontWeight: FontWeight.w800, fontSize: 15)),
        ],
      ),
    );
  }
}
