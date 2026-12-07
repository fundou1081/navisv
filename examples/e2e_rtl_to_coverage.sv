// 端到端示例的输入语料：数据通路 + 随机约束 + 覆盖组。
// 被 examples/e2e_rtl_to_coverage.py 与 docs/e2e_workflow.md 引用。
// C6: 此前文档引用了该文件但仓库中缺失，示例无法运行；此处补齐最小可编译版本。

package e2e_coverage_pkg;
  class data_item;
    rand bit [7:0] data;
    rand bit [1:0] op_mode;

    constraint c_data_range  { data inside { [0:200] }; }
    constraint c_mode3_limit { if (op_mode == 2'b11) { data < 100 }; }
    constraint c_no_zero     { data != 8'd0; }
  endclass
endpackage

module e2e_coverage_demo (
  input  logic       clk,
  input  logic       rst_n,
  input  logic [7:0] data_in,
  input  logic [1:0] op_mode,
  output logic [7:0] data_out,
  output logic       overflow
);
  logic [7:0] mux_out;
  logic [7:0] pipeline_data;
  logic [7:0] processed;

  always_comb begin
    if (op_mode == 2'b11)
      mux_out = {data_in[6:0], 1'b0};
    else
      mux_out = data_in;
  end

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pipeline_data <= 8'd0;
      processed     <= 8'd0;
    end else begin
      pipeline_data <= mux_out;
      processed     <= pipeline_data + 8'd1;
    end
  end

  assign data_out = processed;
  assign overflow = (pipeline_data > 8'd200);

  covergroup cg_data @(posedge clk);
    cp_data: coverpoint data_in {
      bins low  = { [0:63] };
      bins mid  = { [64:127] };
      bins high = { [128:200] };
      bins over = { [201:255] };
    }
    cp_mode: coverpoint op_mode;
    cx_data_mode: cross cp_data, cp_mode;
  endgroup

  cg_data cg_data_inst = new();
endmodule
