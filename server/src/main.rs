mod config;
mod connection;
#[cfg(feature = "wasm-host")]
mod felt_host;
mod protocol;
mod room;
mod store;
#[allow(dead_code)]
mod vault;
#[cfg(feature = "wasm-host")]
mod wasm_host;

use std::net::SocketAddr;
use std::sync::Arc;

use axum::Router;
use axum::response::IntoResponse;
use axum::routing::{get, post};
use room::RoomRegistry;
use tower_http::cors::{Any, CorsLayer};

/// Where the built web client lives, relative to the working directory.
const WEB_CLIENT_DIR: &str = "client/dist";

/// Serve the web client alongside the API, if it has been built.
///
/// The same binary serves both, so `docker run` is the whole of the setup: no
/// second process, no reverse proxy, no CORS between the page and its own
/// server. `/game/{room_id}` serves the game page, so a room link can be
/// pasted and opened; the room id is read from the path by the page itself,
/// which is why one file answers every room.
///
/// When `client/dist` is not there -- a `cargo run` in a checkout that has
/// not run `npm run build` -- `/` answers with the API's entry points instead
/// of a 404, because an empty page at the root of a server that works is a
/// worse answer than a short index of what does.
fn with_web_client(api: Router) -> Router {
    let dist = std::path::Path::new(WEB_CLIENT_DIR);
    if !dist.join("index.html").exists() {
        eprintln!("web client not built ({WEB_CLIENT_DIR}/index.html absent); serving API only");
        return api.route("/", get(api_index));
    }
    eprintln!("serving web client from {WEB_CLIENT_DIR}/");
    api.route_service(
        "/game/{room_id}",
        tower_http::services::ServeFile::new(dist.join("game.html")),
    )
    .fallback_service(tower_http::services::ServeDir::new(dist))
}

/// What `/` says when there is no web client to serve.
async fn api_index() -> impl IntoResponse {
    axum::Json(serde_json::json!({
        "service": "baize-server",
        "version": env!("CARGO_PKG_VERSION"),
        "web_client": "not built; run `npm run build` in client/",
        "endpoints": {
            "GET /health": "liveness",
            "GET /games": "the game catalogue",
            "GET /rooms": "open rooms",
            "POST /rooms": "create a room from a game definition",
            "GET /rooms/{room_id}": "one room's seats and phase",
            "GET /ws/{room_id}": "play, over a WebSocket",
        }
    }))
}

/// Wait for SIGINT (Ctrl+C) or SIGTERM, then return.
async fn shutdown_signal() {
    let ctrl_c = tokio::signal::ctrl_c();

    #[cfg(unix)]
    let terminate = async {
        tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
            .expect("failed to register SIGTERM handler")
            .recv()
            .await;
    };

    #[cfg(not(unix))]
    let terminate = std::future::pending::<()>();

    tokio::select! {
        _ = ctrl_c => { eprintln!("received SIGINT, shutting down gracefully"); }
        _ = terminate => { eprintln!("received SIGTERM, shutting down gracefully"); }
    }
}

#[tokio::main]
async fn main() {
    let data_dir = std::env::var("BAIZE_DATA_DIR").unwrap_or_else(|_| "data".to_string());
    let store = match store::FileStore::new(&data_dir) {
        Ok(s) => {
            eprintln!("persistence enabled: {data_dir}/");
            Arc::new(s) as Arc<dyn store::Store>
        }
        Err(e) => {
            eprintln!("warning: persistence disabled ({e}), running in-memory only");
            Arc::new(store::MemoryStore::new()) as Arc<dyn store::Store>
        }
    };
    let registry = Arc::new(RoomRegistry::with_store(store));

    match registry.restore_from_store().await {
        Ok(0) => {}
        Ok(n) => eprintln!("restored {n} room(s) from store"),
        Err(e) => eprintln!("warning: failed to restore rooms: {e}"),
    }

    let cors = CorsLayer::new()
        .allow_origin(Any)
        .allow_methods(Any)
        .allow_headers(Any);

    let api = Router::new()
        .route("/rooms", post(connection::create_room_handler))
        .route("/rooms", get(connection::list_rooms_handler))
        .route("/rooms/{room_id}", get(connection::room_detail_handler))
        .route("/ws/{room_id}", get(connection::ws_handler))
        .route("/health", get(health))
        .route("/games", get(connection::list_games_handler))
        .route("/games/{file}", get(connection::game_definition_handler))
        .route(
            "/rooms/{room_id}/definition",
            get(connection::room_definition_handler),
        )
        .with_state(registry);

    let app = with_web_client(api).layer(cors);

    let bind_addr = std::env::var("BAIZE_BIND_ADDR").unwrap_or_else(|_| "[::]:8080".to_string());
    let listener = tokio::net::TcpListener::bind(&bind_addr)
        .await
        .unwrap_or_else(|e| panic!("failed to bind {bind_addr}: {e}"));

    eprintln!("baize-server listening on {bind_addr}");
    axum::serve(
        listener,
        app.into_make_service_with_connect_info::<SocketAddr>(),
    )
    .with_graceful_shutdown(shutdown_signal())
    .await
    .expect("server error");
    eprintln!("server shut down cleanly");
}

async fn health() -> &'static str {
    "ok"
}
