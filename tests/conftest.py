# tests/conftest.py
"""
pytest fixtures for navisv tests
"""

import pytest
import os
from types import SimpleNamespace


@pytest.fixture(scope='session')
def test_signal_attrs_content():
    """Test signal attributes SV content"""
    return '''// Test case: signal_attributes verification
// Includes: register outputs, combinational, clock domains, reset conditions
module test_signal_attributes (
    input wire clk,
    input wire clk2,
    input wire rst_n,
    input wire [7:0] a,
    input wire [7:0] b,
    input wire [2:0] sel,
    input wire enable,
    input wire load,
    input wire [7:0] data_in,
    output reg [7:0] result
);

    // 1. Register with async reset + if-else
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            result <= 8'h00;
        else if (enable)
            result <= a + b;
        else if (load)
            result <= data_in;
        else
            result <= 8'h00;
    end

    // 2. Register with sync reset
    reg [7:0] case_out;
    always @(posedge clk) begin
        if (!rst_n)
            case_out <= 8'h00;
        else case (sel)
            3'b000: case_out <= a;
            3'b001: case_out <= b;
            3'b010: case_out <= data_in;
            default: case_out <= 8'h00;
        endcase
    end

    // 3. Register with async reset, no else
    reg [7:0] complex_reg;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            complex_reg <= 8'h00;
        else if (enable)
            complex_reg <= a + b;
    end

    // 4. Register without reset
    reg [7:0] no_reset_reg;
    always @(posedge clk2)
        no_reset_reg <= data_in;

    // 5. Ternary operator wire
    wire [7:0] complex_result = enable ? a + b : 8'h00;

endmodule
'''


UART_TX_CONTENT = '''// Minimal synthetic UART TX used when the external UART RTL is unavailable
module uart_tx (
    input  logic       clk,
    input  logic       rst_n,
    input  logic [7:0] tx_data,
    input  logic       tx_valid,
    output logic       tx,
    output logic       busy
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tx <= 1'b1;
            busy <= 1'b0;
        end else if (tx_valid) begin
            tx <= tx_data[0];
            busy <= 1'b1;
        end else begin
            tx <= 1'b1;
            busy <= 1'b0;
        end
    end
endmodule
'''


UART_CONTROLLER_CONTENT = UART_TX_CONTENT + '''
// Minimal synthetic UART controller used when the external UART RTL is unavailable
module uart_rx (
    input  logic       clk,
    input  logic       rst_n,
    input  logic       rx,
    output logic [7:0] rx_data,
    output logic       rx_valid
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rx_data <= 8'h00;
            rx_valid <= 1'b0;
        end else begin
            rx_data <= {rx_data[6:0], rx};
            rx_valid <= rx;
        end
    end
endmodule

module uart_controller (
    input  logic       clk,
    input  logic       rst_n,
    input  logic [7:0] tx_data,
    input  logic       tx_valid,
    input  logic       rx,
    output logic       tx,
    output logic [7:0] rx_data
);
    logic tx_busy;
    logic rx_valid;

    uart_tx uart_tx (
        .clk(clk), .rst_n(rst_n), .tx_data(tx_data), .tx_valid(tx_valid),
        .tx(tx), .busy(tx_busy)
    );
    uart_rx uart_rx (
        .clk(clk), .rst_n(rst_n), .rx(rx), .rx_data(rx_data), .rx_valid(rx_valid)
    );
endmodule
'''


@pytest.fixture(scope='session')
def uart_rtl(tmp_path_factory):
    """UART RTL paths for tests.

    Set NAVISV_UART_RTL_DIR to use a real design (must contain
    uart_controller.sv and uart_tx.sv). If that directory is incomplete the
    dependent tests skip with a clear reason instead of erroring. Otherwise a
    minimal synthetic design is generated under tmp_path so the suite is
    self-contained.
    """
    external = os.environ.get('NAVISV_UART_RTL_DIR')
    if external:
        controller = os.path.join(external, 'uart_controller.sv')
        tx = os.path.join(external, 'uart_tx.sv')
        missing = [p for p in (controller, tx) if not os.path.isfile(p)]
        if missing:
            pytest.skip(f'NAVISV_UART_RTL_DIR 缺少文件: {missing}')
        return SimpleNamespace(controller=controller, tx=tx, dir=external)

    rtl_dir = tmp_path_factory.mktemp('uart_rtl')
    controller = rtl_dir / 'uart_controller.sv'
    controller.write_text(UART_CONTROLLER_CONTENT)
    tx = rtl_dir / 'uart_tx.sv'
    tx.write_text(UART_TX_CONTENT)
    return SimpleNamespace(controller=str(controller), tx=str(tx), dir=str(rtl_dir))


@pytest.fixture(scope='session')
def test_signal_attrs_file(tmp_path_factory, test_signal_attrs_content):
    """Create a temporary test_signal_attrs.sv file"""
    test_dir = tmp_path_factory.mktemp("test_sv")
    file_path = test_dir / "test_signal_attrs.sv"
    file_path.write_text(test_signal_attrs_content)
    return str(file_path)


@pytest.fixture(scope='session')
def test_apb_uart_content():
    """Test APB UART with errors"""
    return '''// Test APB UART with intentional errors
module apb_uart (
    input wire pclk,
    input wire presetn,
    input wire [31:0] paddr,
    input wire pwrite,
    input wire [31:0] pwdata,
    input wire [31:0] prdata,
    input wire psel,
    input wire penable,
    output reg [7:0] tx_data
);

    typedef enum logic [2:0] {
        RX_DATA    = 3'b106,  // ERROR: binary digit out of range
        RX_STOP    = 3'b107,  // ERROR
        RX_STOP    = 3'b108,  // ERROR: redefined
        IDLE       = 3'b000
    } rx_state_t;

    always @(posedge pclk or negedge presetn) begin
        if (!presetn)
            tx_data <= 8'h00;
        else
            tx_data <= pwdata[7:0];
    end

endmodule
'''


@pytest.fixture(scope='session')
def test_apb_uart_file(tmp_path_factory, test_apb_uart_content):
    """Create a temporary test_apb_uart.sv file with errors"""
    test_dir = tmp_path_factory.mktemp("test_sv")
    file_path = test_dir / "test_apb_uart.sv"
    file_path.write_text(test_apb_uart_content)
    return str(file_path)


@pytest.fixture(scope='session')
def test_filelist_content(test_signal_attrs_file):
    """Test filelist content pointing at the temporary SV file"""
    return f'{test_signal_attrs_file}\n{test_signal_attrs_file}\n'


@pytest.fixture(scope='session')
def test_filelist_file(tmp_path_factory, test_filelist_content):
    """Create a temporary filelist"""
    test_dir = tmp_path_factory.mktemp("test_filelist")
    file_path = test_dir / "test_filelist.f"
    file_path.write_text(test_filelist_content)
    return str(file_path)
