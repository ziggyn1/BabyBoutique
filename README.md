# BabyBoutique — Alintelle (working name)

Prototype / concept demonstrative for a premium Romanian christening boutique. This is not a live store. Photographs are AI-generated illustrations, the working name is not legally cleared, and no orders or payments are processed.

Run locally:
```sh
python3 -m http.server 8080 --directory site
```
Then open http://localhost:8080. Color/motif/name personalization and a mock selection basket are local only. Replace imagery, brand and product information with approved assets before publication.

For an internal Docker preview: mount the `site/` directory read-only in a dedicated Nginx container. Do not expose it publicly until approved.
