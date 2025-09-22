import logging
import threading
from functools import partial
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QListWidget, QTreeWidget, QTreeWidgetItem, QFileDialog,
    QTableWidget, QTableWidgetItem, QMessageBox, QProgressBar, QInputDialog,
    QSplitter, QTabWidget, QSpinBox
)
from PyQt6.QtCore import Qt, pyqtSignal
from opc_client import OPCClient
from recipe_manager import RecipeManager
from opcua import ua
from opcua.ua import UaStatusCodeError

logger = logging.getLogger(__name__)

class DataChangeHandler:
    def datachange_notification(self, node, val, data):
        logger.info("Data change: %s -> %s", node, val)

class MainWindow(QMainWindow):
    # Signals for thread-safe UI updates
    connect_result = pyqtSignal(bool, object)  # ok, client or error
    browse_result = pyqtSignal(object, object)  # tree, error
    write_result = pyqtSignal(object)  # res
    read_node_result = pyqtSignal(str, str, str, str)  # nodeid, value, data_type, error

    def __init__(self):
        super().__init__()
        self.setWindowTitle("OPC UA Recipe Manager")
        self.resize(1100, 700)
        self.opc_client = None
        self.recipe_mgr = RecipeManager()
        self.current_recipe = []  # list of dicts
        self._build_ui()
        self._connect_signals()
        self.statusBar().showMessage("Ready")

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout()
        central.setLayout(main_layout)

        top_bar = QHBoxLayout()
        self.server_input = QLineEdit("opc.tcp://nishant:57888/OpcExpert")
        self.connect_btn = QPushButton("Connect")
        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.setEnabled(False)
        self.browse_depth_input = QSpinBox()
        self.browse_depth_input.setRange(1, 10)
        self.browse_depth_input.setValue(3)
        top_bar.addWidget(QLabel("Server URL:"))
        top_bar.addWidget(self.server_input)
        top_bar.addWidget(self.connect_btn)
        top_bar.addWidget(self.disconnect_btn)
        top_bar.addWidget(QLabel("Browse Depth:"))
        top_bar.addWidget(self.browse_depth_input)
        main_layout.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_widget = QWidget()
        left_layout = QVBoxLayout()
        left_widget.setLayout(left_layout)
        left_layout.addWidget(QLabel("<b>Node Browser</b>"))
        self.node_tree = QTreeWidget()
        self.node_tree.setHeaderLabels(["Name", "NodeId"])
        left_layout.addWidget(self.node_tree)
        self.refresh_btn = QPushButton("Refresh Browse")
        left_layout.addWidget(self.refresh_btn)
        splitter.addWidget(left_widget)

        right_widget = QWidget()
        right_layout = QVBoxLayout()
        right_widget.setLayout(right_layout)

        tabs = QTabWidget()
        editor_tab = QWidget()
        editor_layout = QVBoxLayout()
        editor_tab.setLayout(editor_layout)

        self.recipe_table = QTableWidget(0, 4)
        self.recipe_table.setHorizontalHeaderLabels(["Tag Name", "Node ID", "Value", "Data Type"])
        editor_layout.addWidget(self.recipe_table)

        rtc = QHBoxLayout()
        self.add_row_btn = QPushButton("Add Selected Node")
        self.remove_row_btn = QPushButton("Remove Row")
        self.apply_recipe_btn = QPushButton("Apply Recipe (Write)")
        self.save_recipe_btn = QPushButton("Save Recipe")
        self.load_recipe_btn = QPushButton("Load Recipe")
        self.export_excel_btn = QPushButton("Export Excel")
        self.import_excel_btn = QPushButton("Import Excel")
        rtc.addWidget(self.add_row_btn)
        rtc.addWidget(self.remove_row_btn)
        rtc.addWidget(self.apply_recipe_btn)
        rtc.addWidget(self.save_recipe_btn)
        rtc.addWidget(self.load_recipe_btn)
        rtc.addWidget(self.export_excel_btn)
        rtc.addWidget(self.import_excel_btn)
        editor_layout.addLayout(rtc)
        tabs.addTab(editor_tab, "Recipe Editor")

        list_tab = QWidget()
        list_layout = QVBoxLayout()
        list_tab.setLayout(list_layout)
        self.recipe_list = QListWidget()
        list_layout.addWidget(self.recipe_list)
        refresh_recipes_btn = QPushButton("Refresh Recipes")
        list_layout.addWidget(refresh_recipes_btn)
        tabs.addTab(list_tab, "Saved Recipes")

        right_layout.addWidget(tabs)
        splitter.addWidget(right_widget)

        main_layout.addWidget(splitter)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        main_layout.addWidget(self.progress)

        self.refresh_recipes_btn = refresh_recipes_btn
        self.refresh_recipe_list()

    def _connect_signals(self):
        self.connect_btn.clicked.connect(self._on_connect)
        self.disconnect_btn.clicked.connect(self._on_disconnect)
        self.refresh_btn.clicked.connect(self._on_refresh_browse)
        self.add_row_btn.clicked.connect(self._on_add_selected_node)
        self.remove_row_btn.clicked.connect(self._on_remove_row)
        self.apply_recipe_btn.clicked.connect(self._on_apply_recipe)
        self.save_recipe_btn.clicked.connect(self._on_save_recipe)
        self.load_recipe_btn.clicked.connect(self._on_load_recipe)
        self.export_excel_btn.clicked.connect(self._on_export_excel)
        self.import_excel_btn.clicked.connect(self._on_import_excel)
        self.refresh_recipes_btn.clicked.connect(self.refresh_recipe_list)
        self.recipe_list.itemDoubleClicked.connect(self._on_load_recipe_from_list)
        self.connect_result.connect(self._on_connect_finished)
        self.browse_result.connect(self._on_browse_finished)
        self.write_result.connect(self._on_write_finished)
        self.read_node_result.connect(self._on_read_node_finished)

    def _on_connect(self):
        url = self.server_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Input needed", "Please enter server URL")
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        def task():
            try:
                client = OPCClient(url)
                ok = client.connect()
                if ok:
                    self.connect_result.emit(True, client)
                else:
                    self.connect_result.emit(False, "Connection failed")
            except Exception as e:
                self.connect_result.emit(False, str(e))
        threading.Thread(target=task, daemon=True).start()

    def _on_connect_finished(self, ok, data):
        self.progress.setVisible(False)
        self.progress.setRange(0, 100)
        if ok:
            self.opc_client = data
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(True)
            url = self.server_input.text().strip()
            self.statusBar().showMessage(f"Connected to {url}")
            QMessageBox.information(self, "Connected", f"Connected to {url}")
            self._on_refresh_browse()
        else:
            QMessageBox.critical(self, "Connect failed", str(data))

    def _on_disconnect(self):
        if self.opc_client:
            try:
                self.opc_client.disconnect()
            except Exception:
                pass
            self.opc_client = None
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)
        self.node_tree.clear()
        self.statusBar().showMessage("Disconnected")

    def _on_refresh_browse(self):
        if not self.opc_client:
            QMessageBox.warning(self, "Not connected", "Connect to a server first")
            return
        self.node_tree.clear()
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        def task():
            try:
                depth = self.browse_depth_input.value()
                tree = self.opc_client.browse(depth=depth)
                error = None if tree else "No nodes found. Try increasing browse depth or check server configuration."
            except Exception as e:
                logger.exception("Browse failed: %s", e)
                tree = {}
                error = str(e)
            self.browse_result.emit(tree, error)
        threading.Thread(target=task, daemon=True).start()

    def _on_browse_finished(self, tree, error):
        self.progress.setVisible(False)
        self.progress.setRange(0, 100)
        self._populate_tree(tree)
        if error:
            QMessageBox.critical(self, "Browse Error", error)
            self.statusBar().showMessage("Browse failed")
        elif not tree:
            self.statusBar().showMessage("No nodes found. Try increasing browse depth.")
            QMessageBox.warning(self, "No Nodes", "No nodes found. Try increasing browse depth or verify server configuration.")
        else:
            self.statusBar().showMessage(f"Loaded {len(tree)} top-level nodes")

    def _populate_tree(self, tree):
        self.node_tree.clear()
        def add_items(parent, d):
            for name, meta in d.items():
                item = QTreeWidgetItem([name, meta.get("nodeid", "")])
                parent.addChild(item)
                if meta.get("children"):
                    add_items(item, meta["children"])
        root = self.node_tree.invisibleRootItem()
        add_items(root, tree)
        self.node_tree.expandToDepth(0)
        if not tree:
            self.statusBar().showMessage("No nodes to display")

    def _get_data_type_name(self, node):
        """Convert OPC UA data type node ID to readable name."""
        try:
            data_type = node.get_data_type()
            logger.info("Data type for node %s: %s", node, data_type)
            if data_type == ua.NodeId(ua.ObjectIds.Boolean):
                return "Boolean"
            elif data_type == ua.NodeId(ua.ObjectIds.Int16):
                return "Int16"
            elif data_type == ua.NodeId(ua.ObjectIds.Int32):
                return "Int32"
            elif data_type == ua.NodeId(ua.ObjectIds.Int64):
                return "Int64"
            elif data_type == ua.NodeId(ua.ObjectIds.UInt16):
                return "UInt16"
            elif data_type == ua.NodeId(ua.ObjectIds.UInt32):
                return "UInt32"
            elif data_type == ua.NodeId(ua.ObjectIds.UInt64):
                return "UInt64"
            elif data_type == ua.NodeId(ua.ObjectIds.Float):
                return "Float"
            elif data_type == ua.NodeId(ua.ObjectIds.Double):
                return "Double"
            elif data_type == ua.NodeId(ua.ObjectIds.String):
                return "String"
            elif data_type == ua.NodeId(ua.ObjectIds.Byte):
                return "Byte"
            elif data_type == ua.NodeId(ua.ObjectIds.ByteString):
                return "ByteString"
            elif data_type == ua.NodeId(ua.ObjectIds.BaseDataType):
                # Fallback: check the actual value's type
                try:
                    value = node.get_value()
                    if isinstance(value, list):
                        return f"Array[{type(value[0]).__name__ if value else 'Unknown'}]"
                    return type(value).__name__ if value is not None else "Unknown"
                except Exception as e:
                    logger.error("Failed to infer data type from value for %s: %s", node, e)
                    return "Unknown"
            else:
                return str(data_type)  # Fallback for custom types
        except Exception as e:
            logger.error("Failed to get data type for node %s: %s", node, e)
            return "Unknown"

    def _on_add_selected_node(self):
        sel = self.node_tree.selectedItems()
        if not sel:
            QMessageBox.warning(self, "Select node", "Please select a node in the node browser")
            return
        if not self.opc_client:
            QMessageBox.warning(self, "Not connected", "Connect to a server first")
            return
        nodeid = sel[0].text(1)
        tagname = sel[0].text(0)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        def task():
            try:
                # Verify node exists
                node = self.opc_client._client.get_node(nodeid)
                try:
                    node_class = node.get_node_class()
                except UaStatusCodeError as e:
                    if "BadNodeIdUnknown" in str(e):
                        logger.error("Node %s does not exist in server address space", nodeid)
                        self.read_node_result.emit(nodeid, "", "", f"Node does not exist: {str(e)}")
                        return
                    else:
                        raise e
                if node_class != ua.NodeClass.Variable:
                    logger.info("Node %s is not a variable (NodeClass: %s), skipping read", nodeid, node_class)
                    self.read_node_result.emit(nodeid, "", "", f"Node is not a variable (NodeClass: {node_class})")
                    return
                # Read node value
                values = self.opc_client.read_nodes([nodeid])
                value = values.get(nodeid, {"error": "Failed to read"})
                if isinstance(value, dict) and "error" in value:
                    logger.error("Failed to read value for %s: %s", nodeid, value["error"])
                    value_str = ""
                    error = value["error"]
                else:
                    value_str = str(value) if value != "None" else "None"
                    error = ""
                # Get data type
                data_type = self._get_data_type_name(node)
                self.read_node_result.emit(nodeid, value_str, data_type, error)
            except Exception as e:
                logger.exception("Error processing node %s: %s", nodeid, e)
                self.read_node_result.emit(nodeid, "", "", f"Failed to process node: {str(e)}")
        threading.Thread(target=task, daemon=True).start()
        # Add row immediately with placeholder values
        row = self.recipe_table.rowCount()
        self.recipe_table.insertRow(row)
        self.recipe_table.setItem(row, 0, QTableWidgetItem(tagname))
        self.recipe_table.setItem(row, 1, QTableWidgetItem(nodeid))
        self.recipe_table.setItem(row, 2, QTableWidgetItem("Fetching..."))
        self.recipe_table.setItem(row, 3, QTableWidgetItem("Fetching..."))
        self.statusBar().showMessage(f"Fetching value and type for {tagname}...")

    def _on_read_node_finished(self, nodeid, value, data_type, error):
        self.progress.setVisible(False)
        self.progress.setRange(0, 100)
        # Find the row with the matching nodeid
        for row in range(self.recipe_table.rowCount()):
            if self.recipe_table.item(row, 1) and self.recipe_table.item(row, 1).text() == nodeid:
                tagname = self.recipe_table.item(row, 0).text()
                if error:
                    error_msg = error
                    if "BadNodeIdUnknown" in error:
                        error_msg = "Node does not exist in server. Verify with UaExpert or check server configuration."
                    elif "BadNoAccess" in error:
                        error_msg = "Server denies read access. Check permissions or server configuration."
                    self.recipe_table.setItem(row, 2, QTableWidgetItem("Unreadable"))
                    self.recipe_table.setItem(row, 3, QTableWidgetItem(""))
                    self.statusBar().showMessage(f"Failed to read {tagname}: {error_msg}")
                    QMessageBox.warning(self, "Read Error", f"Cannot read node {tagname} ({nodeid}): {error_msg}")
                else:
                    self.recipe_table.setItem(row, 2, QTableWidgetItem(value))
                    self.recipe_table.setItem(row, 3, QTableWidgetItem(data_type or "Unknown"))
                    self.statusBar().showMessage(f"Added {tagname} with value {value or 'None'} ({data_type or 'Unknown'})")
                break

    def _on_remove_row(self):
        r = self.recipe_table.currentRow()
        if r >= 0:
            self.recipe_table.removeRow(r)

    def _gather_recipe_from_table(self):
        items = []
        for r in range(self.recipe_table.rowCount()):
            tag = self.recipe_table.item(r, 0).text() if self.recipe_table.item(r, 0) else ""
            nid = self.recipe_table.item(r, 1).text() if self.recipe_table.item(r, 1) else ""
            val_item = self.recipe_table.item(r, 2)
            val = val_item.text() if val_item else None
            dt_item = self.recipe_table.item(r, 3)
            dt = dt_item.text() if dt_item else ""
            items.append({"tag_name": tag, "node_id": nid, "value": val, "data_type": dt})
        return items

    def _on_apply_recipe(self):
        if not self.opc_client:
            QMessageBox.warning(self, "Not connected", "Connect to an OPC UA server first")
            return
        items = self._gather_recipe_from_table()
        if not items:
            QMessageBox.warning(self, "Empty", "Recipe has no items")
            return
        writes = {}
        for it in items:
            nid = it["node_id"]
            if nid:
                val = it["value"]
                if val is None or val == "" or val in ["Unreadable", "Invalid Node", "Fetching..."]:
                    continue
                parsed = self._try_parse_value(val)
                writes[nid] = parsed
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        def task():
            try:
                res = self.opc_client.write_nodes(writes)
            except Exception as e:
                res = {"error": str(e)}
            self.write_result.emit(res)
        threading.Thread(target=task, daemon=True).start()

    def _on_write_finished(self, res):
        self.progress.setVisible(False)
        self.progress.setRange(0, 100)
        QMessageBox.information(self, "Write Results", str(res))

    def _try_parse_value(self, s):
        if isinstance(s, (int, float, bool)):
            return s
        s = str(s).strip()
        if s.lower() in ("true", "false"):
            return s.lower() == "true"
        try:
            if "." in s:
                return float(s)
            else:
                return int(s)
        except Exception:
            return s

    def _on_save_recipe(self):
        name, ok = QInputDialog.getText(self, "Recipe name", "Enter recipe name:")
        if not ok or not name:
            return
        items = self._gather_recipe_from_table()
        try:
            path = self.recipe_mgr.save_recipe(name, items)
            QMessageBox.information(self, "Saved", f"Saved to {path}")
            self.refresh_recipe_list()
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _on_load_recipe(self):
        name, ok = QInputDialog.getText(self, "Load recipe", "Enter recipe name to load:")
        if not ok or not name:
            return
        try:
            items = self.recipe_mgr.load_recipe(name)
            self._load_items_into_table(items)
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _on_load_recipe_from_list(self, item):
        name = item.text()
        try:
            items = self.recipe_mgr.load_recipe(name)
            self._load_items_into_table(items)
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _load_items_into_table(self, items):
        self.recipe_table.setRowCount(0)
        for it in items:
            r = self.recipe_table.rowCount()
            self.recipe_table.insertRow(r)
            self.recipe_table.setItem(r, 0, QTableWidgetItem(it.get("tag_name", "")))
            self.recipe_table.setItem(r, 1, QTableWidgetItem(it.get("node_id", "")))
            self.recipe_table.setItem(r, 2, QTableWidgetItem(str(it.get("value", ""))))
            self.recipe_table.setItem(r, 3, QTableWidgetItem(it.get("data_type", "")))

    def _on_export_excel(self):
        name, ok = QInputDialog.getText(self, "Export recipe", "Enter recipe name to export:")
        if not ok or not name:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Excel", f"{name}.xlsx", "Excel Files (*.xlsx)")
        if not path:
            return
        try:
            self.recipe_mgr.export_to_excel(name, path)
            QMessageBox.information(self, "Exported", f"Exported to {path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _on_import_excel(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Excel", "", "Excel Files (*.xlsx)")
        if not path:
            return
        try:
            items = self.recipe_mgr.import_from_excel(path)
            self._load_items_into_table(items)
            QMessageBox.information(self, "Imported", f"Imported {len(items)} rows")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def refresh_recipe_list(self):
        self.recipe_list.clear()
        for name in self.recipe_mgr.list_recipes():
            self.recipe_list.addItem(name)