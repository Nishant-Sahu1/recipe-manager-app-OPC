import logging
import threading
from opcua import Client, ua
from opcua.common import subscription
from opcua.crypto import security_policies

logger = logging.getLogger(__name__)

class OPCClient:
    def __init__(self, server_url: str, username: str = None, password: str = None, timeout: int = 5):
        self.server_url = server_url
        self.username = username
        self.password = password
        self.timeout = timeout
        self._client = None
        self._sub = None
        self._handlers = {}
        self._sub_lock = threading.Lock()

    def connect(self):
        if self._client:
            logger.info("Already have a client, disconnecting first.")
            self.disconnect()
        logger.info("Connecting to OPC UA server %s", self.server_url)
        self._client = Client(self.server_url, timeout=self.timeout)
        if self.username and self.password:
            self._client.set_user(self.username)
            self._client.set_password(self.password)
        try:
            self._client.connect()
            logger.info("Connected to %s", self.server_url)
            return True
        except Exception as e:
            logger.exception("Failed to connect: %s", e)
            self._client = None
            return False

    def disconnect(self):
        try:
            if self._sub:
                try:
                    self._sub.delete()
                except Exception:
                    pass
                self._sub = None
            if self._client:
                self._client.disconnect()
                self._client = None
                logger.info("Disconnected")
        except Exception as e:
            logger.exception("Error during disconnect: %s", e)

    def browse(self, node=None, depth=3):
        """
        Return a nested dictionary of nodes, including objects to browse children but only adding variables to the result.
        depth controls recursion to avoid huge trees.
        """
        if not self._client:
            raise RuntimeError("Client not connected")
        if node is None:
            try:
                node = self._client.get_objects_node()
                logger.info("Browsing from Objects node")
            except Exception as e:
                logger.warning("Failed to get objects node: %s, falling back to root", e)
                node = self._client.get_root_node()
        def _browse(n, level, parent_path=""):
            try:
                children = n.get_children()
                logger.info("Found %d children at level %d for node %s (parent: %s)", len(children), level, str(n), parent_path)
            except Exception as e:
                logger.error("Failed to get children for node %s: %s", str(n), e)
                return {}
            result = {}
            if level <= 0:
                return result
            for ch in children:
                try:
                    node_class = ch.get_node_class()
                    name = ch.get_browse_name().Name
                    nodeid = str(ch.nodeid)
                    current_path = f"{parent_path}.{name}" if parent_path else name
                    logger.info("Node %s (%s) has NodeClass %s", current_path, nodeid, node_class)
                    # Always browse children of objects and variables
                    children_dict = _browse(ch, level-1, current_path)
                    if node_class == ua.NodeClass.Variable:
                        result[name] = {"nodeid": nodeid, "children": children_dict}
                        logger.info("Added variable node %s (%s)", current_path, nodeid)
                    elif node_class == ua.NodeClass.Object:
                        # Include object nodes only if they have children
                        if children_dict:
                            result[name] = {"nodeid": nodeid, "children": children_dict}
                            logger.info("Added object node %s (%s) with children", current_path, nodeid)
                        else:
                            logger.info("Skipping empty object node %s (%s)", current_path, nodeid)
                    else:
                        logger.info("Skipping non-variable/object node %s (%s) (NodeClass: %s)", current_path, nodeid, node_class)
                except Exception as e:
                    logger.error("Error browsing node %s: %s", str(ch), e)
                    name = str(ch.nodeid)
                    result[name] = {"nodeid": name, "children": {}}
            return result
        try:
            return _browse(node, depth)
        except Exception as e:
            logger.exception("Browse failed: %s", e)
            return {}

    def read_nodes(self, nodeids):
        """
        Batch read. nodeids: list of NodeId strings or opcua Node objects
        Returns dict nodeid->value
        """
        if not self._client:
            raise RuntimeError("Client not connected")
        results = {}
        for nid in nodeids:
            try:
                n = self._client.get_node(nid)
                val = n.get_value()
                results[str(nid)] = val
            except Exception as e:
                logger.error("Failed to read value for %s: %s", nid, e)
                results[str(nid)] = {"error": str(e)}
        return results

    def write_nodes(self, writes: dict):
        """
        writes: dict nodeid -> value
        Returns dict nodeid -> success(bool) or error
        """
        if not self._client:
            raise RuntimeError("Client not connected")
        results = {}
        for nid, val in writes.items():
            try:
                n = self._client.get_node(nid)
                n.set_value(val)
                results[str(nid)] = True
            except Exception as e:
                logger.exception("Write error for %s: %s", nid, e)
                results[str(nid)] = {"error": str(e)}
        return results

    def create_subscription(self, handler, period=1000):
        """
        handler must implement datachange_notification(self, node, val, data) or similar.
        Returns subscription object.
        """
        if not self._client:
            raise RuntimeError("Client not connected")
        with self._sub_lock:
            if self._sub:
                try:
                    self._sub.delete()
                except Exception:
                    pass
                self._sub = None
            try:
                self._sub = self._client.create_subscription(period, handler)
                logger.info("Subscription created")
                return self._sub
            except Exception as e:
                logger.exception("Failed to create subscription: %s", e)
                return None

    def subscribe_nodes(self, nodeids, handler, period=500):
        """
        Subscribe to multiple node ids; returns list of handles.
        """
        if not self._client:
            raise RuntimeError("Client not connected")
        if not self._sub:
            self.create_subscription(handler, period)
        handles = []
        for nid in nodeids:
            try:
                node = self._client.get_node(nid)
                handle = self._sub.subscribe_data_change(node)
                handles.append(handle)
            except Exception as e:
                logger.exception("Subscribe error: %s", e)
        return handles

if __name__ == "__main__":
    print("OPCClient module loaded.")