const VERSION = "0.7.0";
const CACHE_CONTROL = "public, max-age=31536000, immutable";

const FILES = {
  setup: {
    key: `v${VERSION}/ARacing-${VERSION}-win64-setup.exe`,
    name: `ARacing-${VERSION}-win64-setup.exe`,
    type: "application/x-msdownload",
  },
  portable: {
    key: `v${VERSION}/ARacing-${VERSION}-win64-portable.zip`,
    name: `ARacing-${VERSION}-win64-portable.zip`,
    type: "application/zip",
  },
  apk: {
    key: `v${VERSION}/ARacing-Companion-${VERSION}.apk`,
    name: `ARacing-Companion-${VERSION}.apk`,
    type: "application/vnd.android.package-archive",
  },
  checksums: {
    key: `v${VERSION}/SHA256SUMS.txt`,
    name: "SHA256SUMS.txt",
    type: "text/plain; charset=utf-8",
    inline: true,
  },
};

const BY_NAME = new Map(Object.values(FILES).map((file) => [file.name, file]));
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
  "Access-Control-Allow-Headers": "Range",
  "Access-Control-Expose-Headers": "Content-Length, Content-Range, Accept-Ranges, ETag",
};

function parseRange(header, size) {
  if (!header || !/^bytes=/.test(header)) return null;
  const match = /^bytes=(\d*)-(\d*)$/.exec(header.trim());
  if (!match) return "invalid";
  const [, first, last] = match;
  if (first === "" && last === "") return "invalid";
  let start;
  let end;
  if (first === "") {
    const suffix = Number(last);
    if (!Number.isFinite(suffix) || suffix <= 0) return "invalid";
    start = Math.max(0, size - suffix);
    end = size - 1;
  } else {
    start = Number(first);
    end = last === "" ? size - 1 : Number(last);
  }
  if (!Number.isFinite(start) || !Number.isFinite(end) || start > end || start >= size) {
    return "invalid";
  }
  if (end >= size) end = size - 1;
  return { offset: start, length: end - start + 1, start, end };
}

function filenameOf(request) {
  const path = new URL(request.url).pathname;
  if (!path.startsWith("/download/")) return "";
  try {
    return decodeURIComponent(path.slice("/download/".length));
  } catch {
    return "";
  }
}

async function handleDownload(request, env, ctx) {
  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: CORS });
  }
  if (!env || !env.RELEASES) {
    return Response.json(
      { ok: false, error: "R2 binding RELEASES is not configured" },
      { status: 503, headers: CORS },
    );
  }

  const name = filenameOf(request);
  if (!name) {
    return Response.redirect(new URL("/#download", request.url).toString(), 302);
  }
  const file = FILES[name] || BY_NAME.get(name);
  if (!file) {
    return Response.json({ ok: false, error: "file not found", version: VERSION }, {
      status: 404,
      headers: CORS,
    });
  }

  const head = request.method === "HEAD";
  const rangeHeader = request.headers.get("Range");

  if (head) {
    const object = await env.RELEASES.head(file.key);
    if (!object) {
      return Response.json({ ok: false, error: "object not found", key: file.key }, {
        status: 404,
        headers: CORS,
      });
    }
    return new Response(null, {
      status: 200,
      headers: downloadHeaders(file, object.size, object, false),
    });
  }

  if (rangeHeader) {
    const meta = await env.RELEASES.head(file.key);
    if (!meta) {
      return Response.json({ ok: false, error: "object not found", key: file.key }, {
        status: 404,
        headers: CORS,
      });
    }
    const range = parseRange(rangeHeader, meta.size);
    if (range === "invalid") {
      return new Response(null, {
        status: 416,
        headers: { ...CORS, "Content-Range": `bytes */${meta.size}`, "Accept-Ranges": "bytes" },
      });
    }
    if (range) {
      const object = await env.RELEASES.get(file.key, {
        range: { offset: range.offset, length: range.length },
      });
      if (!object) {
        return new Response(null, { status: 416, headers: CORS });
      }
      const headers = downloadHeaders(file, meta.size, object, true);
      headers.set("Content-Range", `bytes ${range.start}-${range.end}/${meta.size}`);
      headers.set("Content-Length", String(range.length));
      return new Response(object.body, { status: 206, headers });
    }
  }

  const object = await env.RELEASES.get(file.key);
  if (!object) {
    return Response.json({ ok: false, error: "object not found", key: file.key }, {
      status: 404,
      headers: CORS,
    });
  }
  return new Response(object.body, {
    status: 200,
    headers: downloadHeaders(file, object.size, object, false),
  });
}

function downloadHeaders(file, size, object, partial) {
  const headers = new Headers(CORS);
  headers.set("Content-Type", file.type || object.httpMetadata?.contentType || "application/octet-stream");
  headers.set("Content-Length", String(size));
  headers.set("Accept-Ranges", "bytes");
  headers.set("Cache-Control", CACHE_CONTROL);
  headers.set("X-Content-Type-Options", "nosniff");
  headers.set(
    "Content-Disposition",
    `${file.inline ? "inline" : "attachment"}; filename="${file.name}"`,
  );
  if (object.httpEtag) headers.set("ETag", object.httpEtag);
  if (object.uploaded) headers.set("Last-Modified", object.uploaded.toUTCString());
  if (partial) headers.set("Vary", "Range");
  return headers;
}

const UPLOAD_KEY = /^v[\w.-]+\/[\w.-]+$/;

// 发布用上传端点：Authorization: Bearer <UPLOAD_TOKEN>，PUT body 直接写入 R2。
async function handleUpload(request, env) {
  if (!env.UPLOAD_TOKEN || request.headers.get("Authorization") !== `Bearer ${env.UPLOAD_TOKEN}`) {
    return new Response("unauthorized", { status: 401 });
  }
  if (request.method !== "PUT") {
    return new Response("method not allowed", { status: 405, headers: { Allow: "PUT" } });
  }
  const url = new URL(request.url);
  const key = url.searchParams.get("key") || "";
  if (!UPLOAD_KEY.test(key)) {
    return Response.json({ ok: false, error: "invalid key" }, { status: 400 });
  }
  const object = await env.RELEASES.put(key, request.body, {
    httpMetadata: {
      contentType: url.searchParams.get("type") || "application/octet-stream",
      cacheControl: CACHE_CONTROL,
    },
  });
  return Response.json({ ok: true, key, size: object.size, etag: object.httpEtag });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === "/admin/upload") {
      return handleUpload(request, env);
    }
    if (url.pathname === "/health") {
      return Response.json({ ok: true, app: "ARacing", version: VERSION }, { headers: CORS });
    }
    if (url.pathname === "/download") {
      return Response.redirect(new URL("/#download", request.url).toString(), 302);
    }
    if (url.pathname.startsWith("/download/")) {
      return handleDownload(request, env, ctx);
    }
    return env.ASSETS.fetch(request);
  },
};

export { parseRange };
