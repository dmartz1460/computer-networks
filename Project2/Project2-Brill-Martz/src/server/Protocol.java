package server;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Base64;
import java.util.List;

/**
 * Serializes protocol frames and JSON payloads using only Java's standard library.
 *
 * Dynamic JSON strings must pass through {@link #quote(String)} so quotes,
 * control characters, and backslashes remain valid JSON.
 */
public final class Protocol {
    private Protocol() {
    }

    /** Encodes a JSON payload as UTF-8 Base64 for a protocol field. */
    public static String encodePayload(String json) {
        return Base64.getEncoder().encodeToString(json.getBytes(StandardCharsets.UTF_8));
    }

    /** Decodes a Base64-encoded UTF-8 user field. */
    public static String decodeBase64(String value) {
        return new String(Base64.getDecoder().decode(value), StandardCharsets.UTF_8);
    }

    /** Builds a direct response that echoes the request ID. */
    public static String response(String requestId, boolean success, String json) {
        return "RESPONSE|" + requestId + "|" + (success ? "OK" : "ERROR") + "|" + encodePayload(json);
    }

    /** Builds an unsolicited event frame. */
    public static String event(String json) {
        return "EVENT|" + encodePayload(json);
    }

    /** Builds the standard JSON error object. */
    public static String error(String code, String message) {
        return object("\"code\":\"" + escape(code) + "\",\"message\":\"" + escape(message) + "\"");
    }

    public static String object(String fields) {
        return "{" + fields + "}";
    }

    /** Quotes and escapes one JSON string value. */
    public static String quote(String value) {
        return "\"" + escape(value) + "\"";
    }

    public static String escape(String value) {
        StringBuilder escaped = new StringBuilder();
        for (int index = 0; index < value.length(); index++) {
            char character = value.charAt(index);
            switch (character) {
                case '"' -> escaped.append("\\\"");
                case '\\' -> escaped.append("\\\\");
                case '\b' -> escaped.append("\\b");
                case '\f' -> escaped.append("\\f");
                case '\n' -> escaped.append("\\n");
                case '\r' -> escaped.append("\\r");
                case '\t' -> escaped.append("\\t");
                default -> {
                    if (character < 0x20) {
                        escaped.append(String.format("\\u%04x", (int) character));
                    } else {
                        escaped.append(character);
                    }
                }
            }
        }
        return escaped.toString();
    }

    public static String stringArray(List<String> values) {
        StringBuilder result = new StringBuilder("[");
        for (int index = 0; index < values.size(); index++) {
            if (index > 0) {
                result.append(',');
            }
            result.append(quote(values.get(index)));
        }
        return result.append(']').toString();
    }

    public static String userNames(Board board) {
        return stringArray(board.memberSnapshot().stream().map(Session::username).toList());
    }

    public static String boardLabel(Board board) {
        return board.isPublicBoard() ? "public" : board.name();
    }

    public static String messageSummary(Message message) {
        return object("\"id\":" + quote(message.id())
                + ",\"sender\":" + quote(message.sender())
                + ",\"subject\":" + quote(message.subject())
                + ",\"postDate\":" + quote(message.postDate()));
    }

    public static String messageDetails(Message message) {
        return object("\"id\":" + quote(message.id())
                + ",\"sender\":" + quote(message.sender())
                + ",\"subject\":" + quote(message.subject())
                + ",\"postDate\":" + quote(message.postDate())
                + ",\"content\":" + quote(message.content()));
    }

    /** Returns the current UTC time as an ISO-8601 string. */
    public static String nowUtc() {
        return Instant.now().toString();
    }
}
