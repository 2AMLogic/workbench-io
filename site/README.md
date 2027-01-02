# workbench-io launch page

[workbench-io.2amlogic.com](https://workbench-io.2amlogic.com/) is a Cloudflare Worker with static assets and its own D1 database. It takes free requests for a single launch email. There is no checkout, reservation, payment, email sender or public endpoint for reading the list.

## Local checks

Run from this directory with Python 3, Node with built-in SQLite and Wrangler 4. The checked-in config uses local storage by default for development. The Worker serves only the files selected by `build.py` and the signup API. The five board and housing renders come from [docs/images](../docs/images). The owl is the 2AM Logic mark used on [Agent Workbench](https://workbench.2amlogic.com/owl.png).

```sh
python3 -B build.py
node --test worker.test.mjs signup.test.mjs
wrangler d1 migrations apply DB --local
wrangler dev --local --ip 127.0.0.1 --port 8794
```

Open `http://127.0.0.1:8794/`. Exercise the four gallery choices, five diagrams, 16 program links, hardware and privacy anchors at phone and desktop widths. Use a reserved test address ending in `@example.invalid` locally. Repeat in a different case and check that there is one row. Rebuild after changing assets.

## Interactive assembly

Open [the exploded view](https://workbench-io.2amlogic.com/#exploded) or choose **Exploded**. Use drag or the arrow keys to orbit, Home to reset the viewing angle, and the slider to separate or close the assembly. The two PCB close-ups remain static. With WebGL 2 or gzip decompression unavailable, the gallery keeps the rendered images.

The mesh comes from the [housing generator](../hardware/housing/housing.py) in assembly coordinates. The blue shape is its daughterboard clearance envelope. The slider applies the same displacements in millimetres as the CAD exploded render. Geometry uses indexed triangles, coordinates relative to the PCB centre in 0.005 mm units, and a gzip stream. Regenerate it after changing the housing or KiCad board. This requires KiCad 10 with its footprint model library and CadQuery 2.6.1.

```sh
uv run --no-project --python 3.12 --with cadquery==2.6.1 python -B export_assembly.py
python3 -B build.py
```

Three.js r185 and its MIT license are vendored from [the emulator project](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/tree/781bc9191/site/vendor/three). The build checks the two modules and license against their original SHA-256 manifest. They load from this domain only. Test the direct link, orientation reset, both slider endpoints, reduced motion and switching to the adapter while the model loads. Confirm that a plain visit to the homepage avoids fetching the 3D assets.

## Live operations

Use the 2AM Logic Cloudflare account. The existing Worker is `workbench-io-2amlogic-com` and its database is `workbench-io-launch`. The separate `workbench.2amlogic.com` service has its own resources. The live build looks up the database in the authenticated account and writes an ignored binding file. Neither the build nor the dry run releases a version.

```sh
python3 -B build.py --live
wrangler deploy --config wrangler.live.toml --dry-run
wrangler d1 migrations list DB --remote --config wrangler.live.toml
```

Review pending migrations before applying them. Migration `0001_launch.sql` already exists in production. To release a reviewed version, run `wrangler deploy --config wrangler.live.toml` and check the custom domain over HTTPS. Check that `GET /api/signup` returns 405 and that `/api/list` returns 404. Keep test addresses out of the live list. Check the count without retrieving any addresses with

```sh
wrangler d1 execute DB --remote --config wrangler.live.toml --command "SELECT COUNT(*) AS signups FROM launch_signups"
```

## Signup data

`POST /api/signup` accepts a same-origin JSON object with just an email address. The Worker trims and lowercases the address, uses a Cloudflare rate limiter, and inserts it once. D1 records the address, UTC time and consent notice version. The same success response covers a new or existing address. Addresses are unverified. The launch list gives no evidence of purchases.

Notice 1 covers one product launch email. Honor removal requests sent to the contact listed on the page. Use an authenticated D1 session to remove only the exact normalized address, using a bound parameter, and verify its count is zero. Keep addresses out of logs, command history, source control and tickets. Delete the list after the announcement or cancellation. A different use needs a new consent flow.

## Product claims

- The [emulator programs](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator#protocols) cover 16 families. The [instrument design](../docs/concept.md) calls for five. Each program link is an example. The two-engine 10BASE-T transmit experiment is separate.
- The [FPGA identification run](https://github.com/2AMLogic/sg13cmos5l-protocol-emulator/blob/main/verification/records/fpga-follow-demo/records/20261227-211016-b43805c.md) used separate development boards. Keep its failures on the second pair visible.
- See [the Icepi stand-in](../docs/daughterboard.md#icepi-zero-stand-in) and [controller limits](../firmware/README.md#known-limits) before changing hardware claims. An earlier FPGA prototype remains a possibility. Late 2027 is a planning target for the chip version, conditional on fabrication and hardware testing.
