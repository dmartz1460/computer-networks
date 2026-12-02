package server;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Owns the in-memory boards, connected sessions, and process-wide message IDs.
 *
 * Synchronized operations protect individual state changes. ClientHandler also
 * holds this instance's monitor across multi-step changes and event fanout.
 */
public final class ServerState {
    private final Board publicBoard = new Board("public", "public", true);
    private final Map<String, Board> groups = new LinkedHashMap<>();
    private final Set<Session> sessions = new LinkedHashSet<>();
    private long nextMessageId = 1;

    public ServerState() {
        List<String> names = Arrays.asList("general", "sports", "study", "gaming", "tech");
        for (int index = 0; index < names.size(); index++) {
            String id = Integer.toString(index + 1);
            groups.put(id, new Board(id, names.get(index), false));
        }
    }

    public synchronized void addSession(Session session) {
        sessions.add(session);
    }

    /**
     * Registers a non-empty username if it is unused by every connected session.
     *
     * @return {@code true} only when registration succeeds
     */
    public synchronized boolean register(Session session, String username) {
        if (session.isRegistered() || username.isEmpty()) {
            return false;
        }
        for (Session current : sessions) {
            if (current.isRegistered() && current.username().equals(username)) {
                return false;
            }
        }
        session.register(username);
        return true;
    }

    /** Finds a fixed group by exact ID or case-insensitive name. */
    public synchronized Board findGroup(String value) {
        Board byId = groups.get(value);
        if (byId != null) {
            return byId;
        }
        for (Board group : groups.values()) {
            if (group.name().equalsIgnoreCase(value)) {
                return group;
            }
        }
        return null;
    }

    /** Returns the five fixed private groups in display order. */
    public synchronized List<Board> groups() {
        return new ArrayList<>(groups.values());
    }

    /** Returns the public board owned by this server. */
    public synchronized Board publicBoard() {
        return publicBoard;
    }

    /** Adds a session to a board, returning {@code false} if already a member. */
    public synchronized boolean join(Session session, Board board) {
        if (board.members().contains(session)) {
            return false;
        }
        board.members().add(session);
        if (board.isPublicBoard()) {
            session.setPublicMember(true);
        } else {
            session.privateBoards().add(board);
        }
        return true;
    }

    /** Removes a session from a board, returning {@code false} if not a member. */
    public synchronized boolean leave(Session session, Board board) {
        if (!board.members().remove(session)) {
            return false;
        }
        if (board.isPublicBoard()) {
            session.setPublicMember(false);
        } else {
            session.privateBoards().remove(board);
        }
        return true;
    }

    /** Creates a message with the next server-wide ID and a UTC timestamp. */
    public synchronized Message post(Session session, Board board, String subject, String content) {
        Message message = new Message(Long.toString(nextMessageId++), session.username(),
                Protocol.nowUtc(), subject, content);
        board.messages().add(message);
        return message;
    }

    /** Looks up a message only within the specified board. */
    public synchronized Message findMessage(Board board, String id) {
        for (Message message : board.messages()) {
            if (message.id().equals(id)) {
                return message;
            }
        }
        return null;
    }

    /**
     * Removes a session from all state without broadcasting.
     * Callers that need leave notifications must send them before invoking this method.
     */
    public synchronized void disconnect(Session session) {
        if (session.isDisconnected()) {
            return;
        }
        publicBoard.members().remove(session);
        for (Board group : groups.values()) {
            group.members().remove(session);
        }
        session.setPublicMember(false);
        session.privateBoards().clear();
        session.markDisconnected();
        sessions.remove(session);
    }

    /** Removes a failed recipient from the board whose event could not be sent. */
    public synchronized void removeFromBoard(Session session, Board board) {
        leave(session, board);
    }

    /** Closes all client sockets during server shutdown. */
    public synchronized void closeSessions() {
        for (Session session : new ArrayList<>(sessions)) {
            try {
                session.socket().close();
            } catch (IOException exception) {
                System.err.println("Unable to close client connection: " + exception.getMessage());
            }
            disconnect(session);
        }
    }
}
