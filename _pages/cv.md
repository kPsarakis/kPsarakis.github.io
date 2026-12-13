---
layout: page
permalink: /cv/
title: Curriculum Vitae
meta_description: Curriculum vitae of Kyriakos Psarakis, Software Engineer at Snowflake with a PhD in Data Systems from TU Delft.
nav: true
nav_order: 4
---

{% comment %}
Rendered from `_cv/cv.tex`: `bin/cv_from_latex.py` turns it into
`_data/cv_tex.json` before the build, and the deploy workflow compiles the
same file into the PDF below. Edit the .tex, not this page.
{% endcomment %}
{%- assign cv = site.data.cv_tex -%}
<div class="cv-page">
  <div class="cv-actions">
    {%- if cv.updated -%}
      <span class="cv-updated">Last updated {{ cv.updated | date: '%B %-d, %Y' }}</span>
    {%- endif -%}
    <a href="{{ '/assets/pdf/Kyriakos_CV.pdf' | relative_url }}{% if cv.pdf_version %}?v={{ cv.pdf_version }}{% endif %}" class="btn btn-sm z-depth-0 cv-download" role="button">
      <i class="fa-solid fa-download" aria-hidden="true"></i> Download PDF
    </a>
  </div>
  {%- unless cv -%}
    <p>The CV data is missing. Generate it with <code>python bin/cv_from_latex.py _cv/cv.tex _data/cv_tex.json</code>.</p>
  {%- endunless -%}
  {%- for section in cv.sections %}
    <section class="cv-section" id="{{ section.id }}" aria-labelledby="{{ section.id }}-title">
      <h2 id="{{ section.id }}-title">{{ section.title }}</h2>
      {%- if section.link %}
        <p>
          See the <a href="{{ section.link | relative_url }}">{{ section.title }}</a> page, with PDFs and citation counts. The PDF version of this CV
          lists them all.
        </p>
      {%- endif -%}
      {%- for block in section.blocks -%}
        {%- case block.type -%}
          {%- when 'heading' %}
            <h3 class="cv-subheading">{{ block.title }}</h3>
          {%- when 'entry' %}
            <div class="cv-entry">
              <div class="cv-entry-row">
                <h3 class="cv-entry-title">{{ block.title }}</h3>
                <span class="cv-entry-dates">{{ block.dates }}</span>
              </div>
              <div class="cv-entry-row cv-entry-sub">
                <span>{{ block.org }}</span>
                <span>{{ block.place }}</span>
              </div>
              {%- if block.details %}
                <dl class="cv-details">
                  {%- for row in block.details %}
                    <dt>{{ row.label }}</dt>
                    <dd>{{ row.html }}</dd>
                  {%- endfor %}
                </dl>
              {%- endif -%}
              {%- if block.items %}
                <ul class="cv-list">
                  {%- for item in block.items %}
                    <li>{{ item.html }}</li>
                  {%- endfor %}
                </ul>
              {%- endif %}
            </div>
          {%- when 'list' %}
            <ul class="cv-list">
              {%- for item in block.items %}
                <li>
                  {{ item.html }}
                  {%- if item.children %}
                    <ul>
                      {%- for child in item.children %}
                        <li>{{ child.html }}</li>
                      {%- endfor %}
                    </ul>
                  {%- endif %}
                </li>
              {%- endfor %}
            </ul>
          {%- when 'paragraph' %}
            <p>{{ block.html }}</p>
        {%- endcase -%}
      {%- endfor %}
    </section>
  {%- endfor %}
</div>
