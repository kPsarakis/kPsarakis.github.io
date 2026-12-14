---
layout: page
permalink: /publications/
title: Publications
description:
meta_description: Publications by Kyriakos Psarakis on stream processing, transactional cloud applications, and data management, at SIGMOD, VLDB, ICDE, CIDR, and more.
nav: true
nav_order: 2
---

<!-- _pages/publications.md -->

<!-- Bibsearch Feature -->

{% include bib_search.liquid %}

<div class="publications">

{% comment %}
jekyll-scholar writes each year as an h2 followed by its ol. Wrapping each
pair in a section gives the year a box of its own to stick within while
its entries scroll by (styled as .pub-year in the base Sass).
{% endcomment %}
{% capture bibliography_html %}{% bibliography %}{% endcapture %}
{% assign year_groups = bibliography_html | split: '<h2 class="bibliography">' %}
{% for group in year_groups %}
{% if forloop.first %}
{{ group }}
{% else %}

<section class="pub-year"><h2 class="bibliography">{{ group }}</section>
{% endif %}
{% endfor %}

</div>
