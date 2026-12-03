<?php
/**
 * Plugin Name: Smart Blogging Beast — Discover & E-E-A-T Boost
 * Description: Enables max-image-preview:large for Google Discover and cleans unnecessary head clutter.
 * Version: 1.0.0
 */

if (!defined('ABSPATH')) {
    exit;
}

// 1. Force max-image-preview:large for Google Discover eligibility
add_filter('wp_robots', function (array $robots): array {
    $robots['max-image-preview'] = 'large';
    return $robots;
});

// 2. Fallback meta tag in case a theme/SEO plugin overrides wp_robots
add_action('wp_head', function (): void {
    echo '<meta name="robots" content="max-image-preview:large" />' . "\n";
}, 1);

// 3. Remove WordPress generator version for cleaner security posture
remove_action('wp_head', 'wp_generator');
